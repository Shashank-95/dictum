"""
Paints the shared pill model (pill_model.py) into an RGBA image with Pillow.

Pure drawing, no Win32: it runs on any system, so the Windows pill can be
checked frame by frame on a Mac and compared with the Mac pill.

Shapes are drawn three times larger and scaled down, which gives smooth
anti-aliased edges; text is drawn at final size, where Pillow's own
anti-aliasing is crisper. Shadows and the capsule body change only when the
pill's size or position changes, so they are cached.
"""

import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import pill_model as pm

SS = 3                                   # supersampling factor for shapes

_FONT_CANDIDATES = {
    "regular": [r"C:\Windows\Fonts\segoeui.ttf", "/System/Library/Fonts/SFNS.ttf",
                "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"],
    "semibold": [r"C:\Windows\Fonts\seguisb.ttf", "/System/Library/Fonts/SFNS.ttf",
                 "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf"],
}
_fonts = {}


def font(weight, size_px):
    key = (weight, round(size_px * 4) / 4)
    if key not in _fonts:
        path = next((p for p in _FONT_CANDIDATES[weight] if os.path.exists(p)), None)
        _fonts[key] = ImageFont.truetype(path, key[1]) if path else ImageFont.load_default()
    return _fonts[key]


def measure(text):
    """Width of a message at scale 1, for PillModel."""
    return font("semibold", pm.MSG_FONT).getlength(text)


def _rgb255(rgb):
    return tuple(int(round(c * 255)) for c in rgb)


def _ramp(n, stops):
    """n alpha values (0..1) along x through (location, alpha) stops."""
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    xs = (np.arange(n, dtype=np.float32) + 0.5) / n
    return np.interp(xs, [s[0] for s in stops], [s[1] for s in stops]).astype(np.float32)


def _capsule_mask(size, box, ss=1):
    """L mask of a capsule. box = (left, top, right, bottom) in pixels."""
    m = Image.new("L", (size[0] * ss, size[1] * ss), 0)
    l, t, r, b = (v * ss for v in box)
    ImageDraw.Draw(m).rounded_rectangle((l, t, r, b), radius=(b - t) / 2.0, fill=255)
    return m.resize(size, Image.BOX) if ss > 1 else m


class Renderer:
    def __init__(self, scale=1.0):
        self.scale = scale
        self.size = (int(round(pm.WIN_W * scale)), int(round(pm.WIN_H * scale)))
        self._base_key = None
        self._base = None

    # coordinates: model points (y up) -> pixels (y down)
    def X(self, x):
        return x * self.scale

    def Y(self, y):
        return self.size[1] - y * self.scale

    def render(self, m):
        """The frame for model m as an RGBA image (straight alpha), or None if hidden."""
        if not m.visible:
            return None
        x, y, w, h = m.pill_rect()
        box = (self.X(x), self.Y(y + h), self.X(x + w), self.Y(y))
        img = self._body(box, m.dark).copy()

        if m.shown == pm.MSG:
            self._message(img, m.message(x, y, w, h, m.content), m.dark)
        elif m.shown in (pm.REC, pm.LOCK, pm.PROC):
            self._stroke(img, m.stroke(x, y, w, h, 1.0), m.dark, box)
        return img

    # -- the capsule ----------------------------------------------------------------

    def _body(self, box, dark):
        key = (tuple(round(v * 2) for v in box), dark)
        if key == self._base_key:
            return self._base
        s, size = self.scale, self.size
        img = Image.new("RGBA", size, (0, 0, 0, 0))
        # Two soft shadows: a tight one for contact and a wide one for lift.
        for blur, drop, strength in ((3.0, 1.0, 0.16), (22.0, 9.0, 0.30 if dark else 0.20)):
            l, t, r, b = box
            mask = _capsule_mask(size, (l, t + drop * s, r, b + drop * s), ss=2)
            mask = mask.filter(ImageFilter.GaussianBlur(blur * s / 2.0))
            shade = Image.new("RGBA", size, (0, 0, 0, 0))
            shade.putalpha(mask.point(lambda v, k=strength: int(v * k)))
            img.alpha_composite(shade)
        body_mask = _capsule_mask(size, box, ss=SS)
        fill = (0.105, 0.105, 0.120, 0.97) if dark else (0.985, 0.980, 0.968, 0.98)
        body = Image.new("RGBA", size, _rgb255(fill[:3]) + (0,))
        body.putalpha(body_mask.point(lambda v: int(v * fill[3])))
        img.alpha_composite(body)
        # A lit top rim and a hairline edge: reads as glass, not as a sticker.
        l, t, r, b = box
        rim_h = max(1, int((b - t) / 2))
        rim = np.zeros((size[1], size[0]), dtype=np.float32)
        top = int(t)
        ramp = np.linspace(0.10 if dark else 0.85, 0.0, rim_h, dtype=np.float32)
        rim[top:top + rim_h, :] = ramp[: max(0, min(rim_h, size[1] - top))][:, None]
        rim *= np.asarray(body_mask, dtype=np.float32) / 255.0
        layer = Image.new("RGBA", size, (255, 255, 255, 0))
        layer.putalpha(Image.fromarray((rim * 255).astype(np.uint8)))
        img.alpha_composite(layer)
        edge = Image.new("L", (size[0] * SS, size[1] * SS), 0)
        half = 0.5 * s * SS
        ImageDraw.Draw(edge).rounded_rectangle(
            (l * SS + half, t * SS + half, r * SS - half, b * SS - half),
            radius=((b - t) * SS - 2 * half) / 2.0, outline=255, width=max(1, int(round(s * SS))))
        edge = edge.resize(size, Image.BOX)
        ecol, ea = ((255, 255, 255), 0.16) if dark else ((0, 0, 0), 0.10)
        elayer = Image.new("RGBA", size, ecol + (0,))
        elayer.putalpha(edge.point(lambda v: int(v * ea)))
        img.alpha_composite(elayer)
        self._base_key, self._base = key, img
        return img

    # -- listening / locked / thinking -------------------------------------------------

    def _region(self, box):
        """Pixel area around the capsule that content can touch: (left, top, size)."""
        l, t, r, b = box
        ox, oy = max(0, int(l) - 2), max(0, int(t) - 2)
        rw = min(self.size[0], int(r) + 3) - ox
        rh = min(self.size[1], int(b) + 3) - oy
        return ox, oy, (max(1, rw), max(1, rh))

    def _stroke(self, img, s, dark, box):
        ink = pm.INK[dark]
        sc = self.scale
        ox, oy, rsize = self._region(box)            # draw only around the pill: much faster
        big = (rsize[0] * SS, rsize[1] * SS)
        alpha = np.zeros((big[1], big[0]), dtype=np.float32)      # ink coverage x opacity
        nib = np.zeros_like(alpha)

        def px(xv):
            return (self.X(xv) - ox) * SS

        def py(yv):
            return (self.Y(yv) - oy) * SS

        left, length, cy, a_mid, a_end = s["rule"]
        x0, x1 = int(px(left)), int(px(left + length))
        y0, y1 = int(round(py(cy + 0.5))), int(round(py(cy - 0.5)))
        if x1 > x0 and y1 > y0:
            alpha[y0:y1, x0:x1] = np.maximum(alpha[y0:y1, x0:x1],
                                             _ramp(x1 - x0, ((0, 0), (0.35, a_mid), (1, a_end)))[None, :])

        if s["ribbon"]:
            pts, cy, left, length, a_mid, a_end = s["ribbon"]
            poly = [(px(xv), py(yv)) for xv, yv in pm.smooth_outline(pts, cy)]
            mask = Image.new("L", big, 0)
            ImageDraw.Draw(mask).polygon(poly, fill=255)
            cov = np.asarray(mask, dtype=np.float32) / 255.0
            x0, x1 = int(px(left)), int(px(left + length))
            ramp = np.zeros(big[0], dtype=np.float32)
            ramp[x0:x1] = _ramp(x1 - x0, ((0, 0), (0.42, a_mid), (1, a_end)))
            alpha = np.maximum(alpha, cov * ramp[None, :])

        if s["glow"]:
            pos, cy, al, clip_left, clip_len = s["glow"]
            gx0, gx1 = px(pos - 30.0), px(pos + 6.0)
            cx0, cx1 = int(max(gx0, px(clip_left))), int(min(gx1, px(clip_left + clip_len)))
            gy0, gy1 = int(round(py(cy + 0.9))), int(round(py(cy - 0.9)))
            if cx1 > cx0 and gy1 > gy0:
                full = _ramp(int(gx1 - gx0), ((0, 0), (0.7, al), (1, 0)))
                seg = full[cx0 - int(gx0): cx1 - int(gx0)]
                alpha[gy0:gy1, cx0:cx0 + len(seg)] = np.maximum(alpha[gy0:gy1, cx0:cx0 + len(seg)], seg[None, :])

        if s["nib"]:
            nx, cy, halo, halo_a, dot_a = s["nib"]
            m = Image.new("L", big, 0)
            d = ImageDraw.Draw(m)
            cxp, cyp, r = px(nx), py(cy), halo * sc * SS
            d.ellipse((cxp - r, cyp - r, cxp + r, cyp + r), fill=int(255 * halo_a))
            r = 2.6 * sc * SS
            d.ellipse((cxp - r, cyp - r, cxp + r, cyp + r), fill=int(255 * dot_a))
            nib = np.asarray(m, dtype=np.float32) / 255.0

        if s["timer"]:
            lx, cy, _text, al = s["timer"]
            m = Image.new("L", big, 0)
            d = ImageDraw.Draw(m)
            lw = max(1, int(round(1.5 * sc * SS)))
            a = int(255 * 0.62 * al)
            d.rounded_rectangle((px(lx), py(cy + 2.0), px(lx + 9.0), py(cy - 5.0)), radius=1.8 * sc * SS, fill=a)
            r = 2.5 * sc * SS
            cxp, cyp = px(lx + 4.5), py(cy + 3.6)
            d.arc((cxp - r, cyp - r, cxp + r, cyp + r), 180, 360, fill=a, width=lw)
            d.line((px(lx + 2.0), py(cy + 2.0), px(lx + 2.0), py(cy + 3.6)), fill=a, width=lw)
            d.line((px(lx + 7.0), py(cy + 2.0), px(lx + 7.0), py(cy + 3.6)), fill=a, width=lw)
            alpha = np.maximum(alpha, np.asarray(m, dtype=np.float32) / 255.0)

        # clip everything to the inside of the capsule, scale down, composite
        l, t, r, b = box
        clip = np.asarray(_capsule_mask(big, ((l - ox + sc) * SS, (t - oy + sc) * SS,
                                              (r - ox - sc) * SS, (b - oy - sc) * SS)), dtype=np.float32) / 255.0
        for cov, rgb in ((alpha * clip, ink), (nib * clip, pm.NIB)):
            if cov.max() <= 0:
                continue
            layer = Image.new("RGBA", big, _rgb255(rgb) + (0,))
            layer.putalpha(Image.fromarray((cov * 255).astype(np.uint8)))
            img.alpha_composite(layer.resize(rsize, Image.BOX), (ox, oy))

        d = ImageDraw.Draw(img)
        if s["hint"]:
            lx, cy, text, al = s["hint"]
            d.text((self.X(lx), self.Y(cy)), text, font=font("regular", 11.5 * sc),
                   fill=_rgb255(ink) + (int(255 * al),), anchor="lm")
        if s["timer"]:
            lx, cy, text, al = s["timer"]
            d.text((self.X(lx + 15), self.Y(cy)), text, font=font("semibold", 12.0 * sc),
                   fill=_rgb255(ink) + (int(255 * 0.82 * al),), anchor="lm")

    # -- one-line message ------------------------------------------------------------------

    def _message(self, img, msg, dark):
        dot_x, cy, rgb, text_x, text, a = msg
        sc = self.scale
        cxp, cyp, r = self.X(dot_x + 3.0), self.Y(cy), 3.0 * sc
        ox, oy = int(cxp - r) - 1, int(cyp - r) - 1
        n = int(2 * r) + 3
        m = Image.new("L", (n * SS, n * SS), 0)
        ImageDraw.Draw(m).ellipse(((cxp - r - ox) * SS, (cyp - r - oy) * SS, (cxp + r - ox) * SS, (cyp + r - oy) * SS),
                                  fill=int(255 * a))
        layer = Image.new("RGBA", (n * SS, n * SS), _rgb255(rgb) + (0,))
        layer.putalpha(m)
        img.alpha_composite(layer.resize((n, n), Image.BOX), (ox, oy))
        ImageDraw.Draw(img).text((self.X(text_x), self.Y(cy) - 0.5 * sc), text,
                                 font=font("semibold", pm.MSG_FONT * sc),
                                 fill=_rgb255(pm.INK[dark]) + (int(255 * 0.92 * a),), anchor="lm")


def premultiplied_bgra(img):
    """Bytes for a 32-bit top-down DIB, as UpdateLayeredWindow wants them."""
    a = np.asarray(img, dtype=np.uint16)
    out = np.empty(a.shape, dtype=np.uint8)
    alpha = a[..., 3]
    out[..., 0] = (a[..., 2] * alpha + 127) // 255
    out[..., 1] = (a[..., 1] * alpha + 127) // 255
    out[..., 2] = (a[..., 0] * alpha + 127) // 255
    out[..., 3] = alpha
    return out.tobytes()


if __name__ == "__main__" and len(sys.argv) > 1:
    print(measure(sys.argv[1]))
