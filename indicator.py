"""
The floating pill on macOS: a frosted capsule above the Dock.

What it shows and how it moves lives in pill_model.py, shared with Windows;
this module only paints the model with AppKit and owns the window.

All public methods must be called on the main thread.
"""

import time

import objc
from AppKit import (
    NSApp, NSAppearance, NSWindow, NSView, NSColor, NSBezierPath, NSFont, NSScreen, NSEvent,
    NSWindowStyleMaskBorderless, NSBackingStoreBuffered, NSShadow,
    NSAttributedString, NSFontAttributeName, NSForegroundColorAttributeName,
    NSGradient, NSGraphicsContext, NSImage, NSVisualEffectView, NSRunLoop,
)
from Foundation import NSObject, NSTimer, NSMakeRect, NSMakeSize, NSMakePoint

from pill_model import (INK, LOCK, MSG, MSG_FONT, NIB, PILL_H, PROC, REC, RIBBON_H,
                        WIN_H, WIN_W, PillModel)

_WINDOW_LEVEL = 25                      # status-window level: above normal apps
_JOIN_ALL_SPACES  = 1 << 0
_STATIONARY       = 1 << 4
_FULLSCREEN_AUX   = 1 << 8
_COMMON_MODES = "kCFRunLoopCommonModes"


def _rgba(r, g, b, a):
    return NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, max(0.0, min(1.0, a)))


def _capsule(x, y, w, h):
    return NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        NSMakeRect(x, y, w, h), h / 2.0, h / 2.0)


def _text(string, size, weight, color, mono=False):
    font = (NSFont.monospacedDigitSystemFontOfSize_weight_(size, weight) if mono
            else NSFont.systemFontOfSize_weight_(size, weight))
    return NSAttributedString.alloc().initWithString_attributes_(
        string, {NSFontAttributeName: font, NSForegroundColorAttributeName: color})


def _measure(text):
    return _text(text, MSG_FONT, 0.16, NSColor.whiteColor()).size().width


def _smooth_path(points):
    """A closed outline through `points` (top edge) and their mirror image below."""
    def through(path, pts):
        for i in range(1, len(pts)):
            p0 = pts[max(0, i - 2)]
            p1, p2 = pts[i - 1], pts[i]
            p3 = pts[min(len(pts) - 1, i + 1)]
            c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
            c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
            path.curveToPoint_controlPoint1_controlPoint2_(p2, c1, c2)
    cy = points[0][1]
    top = points
    bottom = [(x, 2 * cy - y) for x, y in reversed(points)]
    path = NSBezierPath.bezierPath()
    path.moveToPoint_(top[0])
    through(path, top)
    through(path, [top[-1]] + bottom)
    path.closePath()
    return path


def _gradient(rgb, stops):
    """Horizontal gradient of one colour through (location, alpha) stops."""
    return NSGradient.alloc().initWithColors_atLocations_colorSpace_(
        [_rgba(*rgb, al) for _loc, al in stops], tuple(loc for loc, _al in stops),
        _rgba(*rgb, 1).colorSpace())


class PillView(NSView):
    """Paints the shared model. `solid=True` paints an opaque body (no blur behind)."""

    def initWithFrame_(self, frame):
        self = objc.super(PillView, self).initWithFrame_(frame)
        if self is None:
            return None
        self.m = PillModel(_measure)
        self.solid = False
        return self

    @objc.python_method
    def pill_rect(self):
        b = self.bounds().size
        return self.m.pill_rect(b.width, b.height)

    def isOpaque(self):
        return False

    def drawRect_(self, _rect):
        m = self.m
        if not m.visible:
            return
        x, y, w, h = self.pill_rect()
        a = m.alpha if self.solid else 1.0     # the window fades when live
        dark = m.dark
        body = _capsule(x, y, w, h)

        # Two soft shadows, drawn only outside the capsule so the glass stays clear:
        # a tight one for contact and a wide one for lift.
        ctx = NSGraphicsContext.currentContext()
        for blur, drop, strength in ((3.0, -1.0, 0.16), (22.0, -9.0, 0.30 if dark else 0.20)):
            ctx.saveGraphicsState()
            outside = NSBezierPath.bezierPathWithRect_(self.bounds())
            outside.appendBezierPath_(body)
            outside.setWindingRule_(1)                # even-odd
            outside.addClip()
            sh = NSShadow.alloc().init()
            sh.setShadowColor_(_rgba(0, 0, 0, strength * a))
            sh.setShadowBlurRadius_(blur)
            sh.setShadowOffset_(NSMakeSize(0, drop))
            sh.set()
            _rgba(0, 0, 0, 0.9).setFill()
            body.fill()
            ctx.restoreGraphicsState()

        # Body: opaque when solid, otherwise a tint over the live blur.
        if dark:
            fill = _rgba(0.105, 0.105, 0.120, 0.97 * a) if self.solid else _rgba(0.09, 0.09, 0.105, 0.55)
        else:
            fill = _rgba(0.985, 0.980, 0.968, 0.98 * a) if self.solid else _rgba(1.0, 0.995, 0.985, 0.62)
        fill.setFill()
        body.fill()

        # A hairline edge and a lit top rim: reads as glass, not as a sticker.
        ctx.saveGraphicsState()
        body.addClip()
        rim = NSGradient.alloc().initWithStartingColor_endingColor_(
            _rgba(1, 1, 1, (0.10 if dark else 0.85) * a), _rgba(1, 1, 1, 0.0))
        rim.drawInRect_angle_(NSMakeRect(x, y + h * 0.5, w, h * 0.5), -90)
        ctx.restoreGraphicsState()
        edge = _capsule(x + 0.5, y + 0.5, w - 1, h - 1)
        edge.setLineWidth_(1.0)
        (_rgba(1, 1, 1, 0.16 * a) if dark else _rgba(0, 0, 0, 0.10 * a)).setStroke()
        edge.stroke()

        ctx.saveGraphicsState()
        _capsule(x + 1, y + 1, w - 2, h - 2).addClip()
        if m.shown == MSG:
            self._draw_message(m.message(x, y, w, h, a * m.content))
        elif m.shown in (REC, LOCK, PROC):
            self._draw_stroke(m.stroke(x, y, w, h, a))
        ctx.restoreGraphicsState()

    @objc.python_method
    def _draw_stroke(self, s):
        ink = INK[self.m.dark]
        ctx = NSGraphicsContext.currentContext()

        left, length, cy, a_mid, a_end = s["rule"]
        _gradient(ink, ((0.0, 0.0), (0.35, a_mid), (1.0, a_end))).drawInRect_angle_(
            NSMakeRect(left, cy - 0.5, length, 1.0), 0)

        if s["ribbon"]:
            pts, cy, left, length, a_mid, a_end = s["ribbon"]
            ctx.saveGraphicsState()
            _smooth_path(pts).addClip()
            _gradient(ink, ((0.0, 0.0), (0.42, a_mid), (1.0, a_end))).drawInRect_angle_(
                NSMakeRect(left, cy - RIBBON_H - 2, length, 2 * RIBBON_H + 4), 0)
            ctx.restoreGraphicsState()

        if s["glow"]:
            pos, cy, al, clip_left, clip_len = s["glow"]
            ctx.saveGraphicsState()
            NSBezierPath.bezierPathWithRect_(NSMakeRect(clip_left, cy - 2, clip_len, 4)).addClip()
            _gradient(ink, ((0.0, 0.0), (0.7, al), (1.0, 0.0))).drawInRect_angle_(
                NSMakeRect(pos - 30.0, cy - 0.9, 36.0, 1.8), 0)
            ctx.restoreGraphicsState()

        if s["nib"]:
            nx, cy, halo, halo_a, dot_a = s["nib"]
            _rgba(*NIB, halo_a).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(nx - halo, cy - halo, 2 * halo, 2 * halo)).fill()
            _rgba(*NIB, dot_a).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(nx - 2.6, cy - 2.6, 5.2, 5.2)).fill()

        if s["hint"]:
            lx, cy, text, al = s["hint"]
            t = _text(text, 11.5, 0.12, _rgba(*ink, al))
            t.drawAtPoint_(NSMakePoint(lx, cy - t.size().height / 2.0))
        if s["timer"]:
            lx, cy, text, al = s["timer"]
            self._draw_lock(lx, cy, _rgba(*ink, 0.62 * al))
            t = _text(text, 12.0, 0.2, _rgba(*ink, 0.82 * al), mono=True)
            t.drawAtPoint_(NSMakePoint(lx + 15, cy - t.size().height / 2.0))

    @objc.python_method
    def _draw_lock(self, lx, cy, color):
        color.set()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(lx, cy - 5.0, 9.0, 7.0), 1.8, 1.8).fill()
        shackle = NSBezierPath.bezierPath()
        shackle.setLineWidth_(1.5)
        shackle.moveToPoint_(NSMakePoint(lx + 2.0, cy + 2.0))
        shackle.lineToPoint_(NSMakePoint(lx + 2.0, cy + 3.6))
        shackle.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
            NSMakePoint(lx + 4.5, cy + 3.6), 2.5, 180.0, 0.0, True)
        shackle.lineToPoint_(NSMakePoint(lx + 7.0, cy + 2.0))
        shackle.stroke()

    @objc.python_method
    def _draw_message(self, msg):
        dot_x, cy, rgb, text_x, text, a = msg
        _rgba(*rgb, a).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(dot_x, cy - 3, 6, 6)).fill()
        t = _text(text, MSG_FONT, 0.16, _rgba(*INK[self.m.dark], 0.92 * a))
        t.drawAtPoint_(NSMakePoint(text_x, cy - t.size().height / 2.0 + 0.5))


def _system_dark():
    try:
        best = NSApp.effectiveAppearance().bestMatchFromAppearancesWithNames_(
            ["NSAppearanceNameAqua", "NSAppearanceNameDarkAqua"])
        return best == "NSAppearanceNameDarkAqua"
    except Exception:
        return False


class _Ticker(NSObject):
    def initWithOwner_(self, owner):
        self = objc.super(_Ticker, self).init()
        if self is None:
            return None
        self._owner = owner
        return self

    def tick_(self, _timer):
        self._owner._frame()


def _mask_image():
    """Stretchable capsule used to clip the blur to the pill shape."""
    def draw(rect):
        NSColor.blackColor().setFill()
        _capsule(0, 0, rect.size.width, rect.size.height).fill()
        return True
    img = NSImage.imageWithSize_flipped_drawingHandler_(
        NSMakeSize(PILL_H + 2, PILL_H), False, draw)
    img.setCapInsets_((0.0, PILL_H / 2.0, 0.0, PILL_H / 2.0))   # top,left,bottom,right
    img.setResizingMode_(0)                                      # stretch
    return img


class RecordingIndicator:
    """Owns the window. on_frame() is called ~60x/s while the pill is visible."""

    def __init__(self, on_frame=None):
        self._on_frame = on_frame
        self._timer = None
        self._ticker = _Ticker.alloc().initWithOwner_(self)
        self._last = 0.0
        self._hide_at = None
        self._view = PillView.alloc().initWithFrame_(NSMakeRect(0, 0, WIN_W, WIN_H))
        self._fx = None
        self._win = self._build_window()

    def _build_window(self):
        """A borderless window on every Space, full-screen apps included."""
        w = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, WIN_W, WIN_H), NSWindowStyleMaskBorderless,
            NSBackingStoreBuffered, False)
        w.setLevel_(_WINDOW_LEVEL)
        w.setOpaque_(False)
        w.setBackgroundColor_(NSColor.clearColor())
        w.setHasShadow_(False)
        w.setIgnoresMouseEvents_(True)
        w.setCollectionBehavior_(_JOIN_ALL_SPACES | _STATIONARY | _FULLSCREEN_AUX)
        w.setHidesOnDeactivate_(False)
        w.setReleasedWhenClosed_(False)
        w.setAlphaValue_(0.0)

        root = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, WIN_W, WIN_H))
        self._view.removeFromSuperview()
        if self._fx is not None:
            self._fx.removeFromSuperview()
        else:
            try:
                fx = NSVisualEffectView.alloc().initWithFrame_(NSMakeRect(0, 0, 100, PILL_H))
                fx.setMaterial_(13)          # HUD window
                fx.setBlendingMode_(0)       # blur what is behind the window
                fx.setState_(1)              # always active
                fx.setMaskImage_(_mask_image())
                self._fx = fx
            except Exception:
                self._view.solid = True
        if self._fx is not None:
            root.addSubview_(self._fx)
        root.addSubview_(self._view)
        w.setContentView_(root)
        return w

    # -- public --------------------------------------------------------------

    def set_key_glyph(self, glyph):
        self._view.m.key_glyph = glyph

    def show_recording(self):
        self._show(REC)

    def show_locked(self):
        self._show(LOCK)

    def show_processing(self):
        self._show(PROC)

    def show_message(self, text, seconds=2.4, warn=True):
        self._show(MSG, text, warn)
        self._hide_at = time.time() + seconds

    def push_levels(self, levels):
        self._view.m.push_levels(levels)

    def hide(self):
        self._hide_at = None
        self._view.m.set_mode(None)

    @property
    def visible(self):
        return self._timer is not None

    # -- internals -------------------------------------------------------------

    def _show(self, mode, msg="", warn=True):
        self._hide_at = None
        fresh = self._timer is None
        if fresh:
            self._place()
            self._match_system()
        self._view.m.set_mode(mode, msg, warn)
        if fresh:
            self._last = time.time()
            self._apply()
            # macOS can, after long uptimes, pin the window to one desktop so it
            # never shows over full-screen apps. Re-assert "all Spaces" on every
            # show, and if it is still not on the Space in front, start afresh.
            self._win.setCollectionBehavior_(_JOIN_ALL_SPACES | _STATIONARY | _FULLSCREEN_AUX)
            self._win.orderFrontRegardless()
            if not self._win.isOnActiveSpace():
                print(time.strftime("%Y-%m-%d %H:%M:%S") +
                      " pill window was not on this desktop; rebuilt it", flush=True)
                stale = self._win
                self._win = self._build_window()
                stale.orderOut_(None)
                self._place()
                self._apply()
                self._win.orderFrontRegardless()
            self._timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(
                1.0 / 60.0, self._ticker, "tick:", None, True)
            NSRunLoop.mainRunLoop().addTimer_forMode_(self._timer, _COMMON_MODES)

    def _match_system(self):
        """Light glass in light mode, dark glass in dark mode."""
        dark = _system_dark()
        self._view.m.dark = dark
        if self._fx is not None:
            self._fx.setMaterial_(13 if dark else 6)         # HUD window / popover
            self._fx.setAppearance_(NSAppearance.appearanceNamed_(
                "NSAppearanceNameVibrantDark" if dark else "NSAppearanceNameVibrantLight"))

    def _place(self):
        """Bottom centre of whichever screen the pointer is on."""
        mouse = NSEvent.mouseLocation()
        screen = NSScreen.mainScreen()
        for s in NSScreen.screens():
            f = s.frame()
            if (f.origin.x <= mouse.x < f.origin.x + f.size.width and
                    f.origin.y <= mouse.y < f.origin.y + f.size.height):
                screen = s
                break
        if screen is None:
            return
        vf = screen.visibleFrame()
        x = vf.origin.x + (vf.size.width - WIN_W) / 2.0
        y = vf.origin.y + 6.0
        self._win.setFrameOrigin_(NSMakePoint(round(x), round(y)))

    def _frame(self):
        now = time.time()
        dt, self._last = now - self._last, now
        if self._on_frame is not None:
            try:
                self._on_frame()
            except Exception as e:
                print(f"[VoiceType] frame callback error: {e}", flush=True)
        if self._hide_at is not None and now >= self._hide_at:
            self.hide()
        alive = self._view.m.step(dt)
        self._apply()
        if not alive:
            self._timer.invalidate()
            self._timer = None
            self._win.orderOut_(None)

    def _apply(self):
        v = self._view
        self._win.setAlphaValue_(v.m.alpha)
        if self._fx is not None:
            x, y, w, h = v.pill_rect()
            self._fx.setFrame_(NSMakeRect(x, y, w, h))
        v.setNeedsDisplay_(True)
