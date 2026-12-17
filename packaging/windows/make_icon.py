"""Writes Dictum.ico (app and installer icon): the Mac app tile, drawn with Pillow."""
import sys

from PIL import Image, ImageDraw

INK, VERMILION = (20, 19, 17, 255), (232, 69, 44, 255)


def tile(size):
    ss = 4
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    inset = s * 0.06
    side = s - 2 * inset
    top = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    grad = Image.linear_gradient("L").resize((s, s))
    light, dark = (255, 254, 253), (236, 232, 224)
    body = Image.merge("RGB", [g.point(lambda v, a=a, b=b: int(a + (b - a) * v / 255)) for g, a, b in
                               zip((grad, grad, grad), light, dark)])
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((inset, inset, inset + side, inset + side), radius=side * 0.225, fill=255)
    top.paste(body, (0, 0), mask)
    img.alpha_composite(top)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((inset, inset, inset + side, inset + side), radius=side * 0.225,
                        outline=(0, 0, 0, 30), width=max(1, s // 256))
    u = side * 0.68 / 64.0
    ox = inset + (side - 64 * u) / 2.0 - u
    oy = inset + (side - 64 * u) / 2.0
    d.rounded_rectangle((ox + 15 * u, oy + 13 * u, ox + 23 * u, oy + 51 * u), radius=4 * u, fill=VERMILION)
    w = int(8 * u)
    # Pillow strokes an arc inward from its box: grow the box by half the stroke so
    # the stroke is centred on radius 17, where the round end caps sit.
    r = 17 * u + w / 2
    d.arc((ox + 30 * u - r, oy + 32 * u - r, ox + 30 * u + r, oy + 32 * u + r), 270, 90, fill=INK, width=w)
    for cy in (15, 49):
        d.ellipse((ox + 30 * u - w / 2, oy + cy * u - w / 2, ox + 30 * u + w / 2, oy + cy * u + w / 2), fill=INK)
    return img.resize((size, size), Image.LANCZOS)


big = tile(256)
big.save(sys.argv[1], sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
big.save(sys.argv[1].replace(".ico", ".png"))
