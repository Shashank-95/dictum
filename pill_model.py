"""
The pill's behaviour and geometry, shared by the Mac and Windows renderers.

The voice is drawn as a line of ink: sound enters at a nib on the right and
trails away to the left as a soft ribbon, the way a pen lays down a stroke.

  listening    the ribbon follows the real microphone level
  locked       ribbon + lock + elapsed time (hands-free dictation)
  thinking     the stroke settles to a line and a highlight runs along it
               while the pill draws in on itself
  message      one short line (errors, hints), then it leaves on its own

Every size, position and opacity eases toward its target each frame. This
module holds all of that state and turns it into a platform-neutral list of
things to draw (layout()); a renderer only paints what it is told. Pure
Python: no AppKit, no Win32, so it is tested and shared as is.

Coordinates are in points with y growing upward (as on macOS); a renderer
whose y grows downward flips them.
"""

import math
from collections import deque

WIN_W, WIN_H = 360.0, 84.0             # the window the pill lives in
PILL_H = 38.0
PAD = 20.0                             # space between the capsule edge and its content
RIBBON_W = 112.0                       # length of the ink stroke
RIBBON_H = 11.0                        # its greatest half-height
SPAN = 40                              # microphone readings visible along the stroke
SIDE_W = 74.0                          # room for the lock and timer when locked
MSG_FONT = 12.5                        # message text size; renderers measure with this

REC, LOCK, PROC, MSG = "rec", "lock", "proc", "msg"

NIB = (0.910, 0.271, 0.173)            # vermilion: the one accent
AMBER = (0.86, 0.55, 0.10)             # warnings
GREEN = (0.20, 0.62, 0.36)             # confirmations
INK = {False: (0.075, 0.071, 0.063), True: (0.953, 0.945, 0.925)}   # light / dark mode


def ease(cur, target, dt, rate):
    return cur + (target - cur) * (1.0 - math.exp(-dt * rate))


def smooth_outline(points, cy, per_segment=6):
    """
    The closed ribbon outline as a dense polygon: a Catmull-Rom curve through
    `points` (the top edge, y above cy) and its mirror image below. Renderers
    without curves (Windows) fill this; macOS draws the same curve natively.
    """
    def curve(pts):
        out = [pts[0]]
        for i in range(1, len(pts)):
            p0, p1, p2 = pts[max(0, i - 2)], pts[i - 1], pts[i]
            p3 = pts[min(len(pts) - 1, i + 1)]
            c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
            c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
            for s in range(1, per_segment + 1):
                t = s / per_segment
                u = 1.0 - t
                out.append((u ** 3 * p1[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p2[0],
                            u ** 3 * p1[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p2[1]))
        return out
    top = curve(points)
    bottom = curve([points[-1]] + [(x, 2 * cy - y) for x, y in reversed(points)])
    return top + bottom[1:]


class PillModel:
    """
    State and animation of the pill. `measure(text)` returns the width in
    points of a message drawn at MSG_FONT; it is the one thing a renderer
    must provide.
    """

    def __init__(self, measure):
        self.measure = measure
        self.mode = None
        self.shown = None              # what to draw; outlives `mode` while fading out
        self.dark = False              # follows the system appearance
        self.key_glyph = "⌥"
        self.msg = ""
        self.msg_color = AMBER
        self.t_mode = 0.0              # seconds since the mode began
        self.t = 0.0                   # running clock for idle motion
        self.width = 60.0
        self.alpha = 0.0
        self.rise = -8.0
        self.target_width = 60.0
        self.target_alpha = 0.0
        self.content = 0.0             # content cross-fade 0..1
        self.proc_mix = 0.0            # 0 = live stroke, 1 = thinking
        self.lock_mix = 0.0            # 0 = hold layout, 1 = locked layout
        self.levels = deque(maxlen=SPAN + 8)   # microphone readings, newest last
        self.count = 0                 # readings received in this recording
        self.head = 0.0                # where the nib is, in readings (chases count)
        self.live = 0.0                # loudness right now, eased, for the nib
        self.rec_started = 0.0         # model-clock time the recording began

    # -- state -----------------------------------------------------------------

    def set_mode(self, mode, msg="", warn=True):
        prev = self.mode
        self.mode = mode
        if mode is not None:
            self.shown = mode
        self.t_mode = 0.0
        if mode in (REC, LOCK) and prev not in (REC, LOCK):
            self.levels.clear()
            self.count = 0
            self.head = 0.0
            self.live = 0.0
            self.rec_started = self.t
            self.proc_mix = 0.0
            self.lock_mix = 0.0
        if mode == MSG:
            self.msg = msg
            self.msg_color = AMBER if warn else GREEN
            self.content = 0.0
        if mode is None:
            self.target_alpha = 0.0
        else:
            self.target_alpha = 1.0
            self.target_width = self.width_for(mode)
            if prev is None and self.alpha < 0.05:
                self.width = self.target_width * 0.80     # grow in, don't pop
                self.rise = -8.0

    def width_for(self, mode):
        if mode == REC:
            return PAD + RIBBON_W + PAD
        if mode == LOCK:
            return PAD + SIDE_W + RIBBON_W + PAD
        if mode == PROC:
            return PAD + 56.0 + PAD
        if mode == MSG:
            return min(WIN_W - 28, PAD - 2 + 6 + 9 + self.measure(self.msg) + PAD)
        return 60.0

    def push_levels(self, levels):
        """Feed microphone levels (0..1), oldest first."""
        for lv in levels:
            self.levels.append(lv)
            self.count += 1

    def step(self, dt):
        """Advance the animation by dt seconds. Returns False once fully hidden."""
        dt = min(dt, 0.1)
        self.t += dt
        self.t_mode += dt
        self.width = ease(self.width, self.target_width, dt, 15.0)
        self.alpha = ease(self.alpha, self.target_alpha, dt,
                          18.0 if self.target_alpha > 0.5 else 22.0)
        self.rise = ease(self.rise, 0.0 if self.target_alpha > 0.5 else -6.0, dt, 16.0)
        self.content = ease(self.content, 1.0, dt, 12.0)
        self.proc_mix = ease(self.proc_mix, 1.0 if self.mode == PROC else 0.0, dt, 8.0)
        self.lock_mix = ease(self.lock_mix, 1.0 if self.mode == LOCK else 0.0, dt, 12.0)
        self.head = ease(self.head, float(self.count), dt, 16.0)    # the stroke glides, never steps
        now = self.levels[-1] if self.levels and self.mode in (REC, LOCK) else 0.0
        self.live = ease(self.live, now, dt, 26.0 if now > self.live else 9.0)
        return not (self.target_alpha == 0.0 and self.alpha < 0.01)

    @property
    def visible(self):
        return self.alpha >= 0.005

    def pill_rect(self, bw=WIN_W, bh=WIN_H):
        return ((bw - self.width) / 2.0, (bh - PILL_H) / 2.0 + self.rise, self.width, PILL_H)

    # -- what to draw ------------------------------------------------------------

    def stroke(self, x, y, w, h, a):
        """
        The listening / locked / thinking content, as plain numbers:
          rule    (left, length, cy, alpha_mid, alpha_end)
          ribbon  None or (top_points, cy, left, length, alpha_mid, alpha_end)
          glow    None or (centre_x_end, cy, alpha, clip_left, clip_length)
          nib     None or (x, cy, halo_radius, halo_alpha, dot_alpha)
          hint    None or (x, cy, text, alpha)
          timer   None or (x, cy, text, alpha)       lock glyph at x, text at x + 15
        """
        ink_live = 1.0 - self.proc_mix
        cy = y + h / 2.0
        right = x + w - PAD
        length = min(RIBBON_W, max(24.0, w - 2 * PAD - SIDE_W * self.lock_mix))
        left = right - length
        out = {"rule": (left, length, cy, (0.16 + 0.10 * self.proc_mix) * a, (0.22 + 0.10 * self.proc_mix) * a),
               "ribbon": None, "glow": None, "nib": None, "hint": None, "timer": None}

        if ink_live > 0.02:
            step_px = length / SPAN
            lv = list(self.levels)
            first = self.count - len(lv)             # index of lv[0] within the recording
            pts = []
            n = 34
            for k in range(n + 1):
                u = k / n                            # 0 = oldest (left), 1 = nib (right)
                px = left + u * length
                pos = self.head - (right - px) / step_px - first      # reading under this point
                amp = 0.0
                if lv and pos > -1.0:
                    i = int(math.floor(pos))
                    f = pos - i
                    v0 = lv[i] if 0 <= i < len(lv) else 0.0
                    v1 = lv[i + 1] if 0 <= i + 1 < len(lv) else v0
                    amp = v0 + (v1 - v0) * f
                # ink gathers just behind the nib and thins as it ages
                taper = min(1.0, (1.0 - u) * 7.0) * (0.30 + 0.70 * u ** 0.6) * min(1.0, u * 9.0)
                breath = 0.035 * (1.0 + math.sin(self.t * 2.1 + u * 9.0)) * min(1.0, (1.0 - u) * 5.0)
                half = 0.6 + (max(amp, 0.0) ** 0.85 * taper + breath) * RIBBON_H * ink_live
                pts.append((px, cy + half))
            pts[0] = (pts[0][0], cy + 0.5)
            pts[-1] = (pts[-1][0], cy + 0.5)
            out["ribbon"] = (pts, cy, left, length, 0.70 * ink_live * a, 0.94 * ink_live * a)
            halo = 3.6 + 3.4 * self.live
            out["nib"] = (right, cy, halo, (0.08 + 0.14 * self.live) * ink_live * a, ink_live * a)

        if self.proc_mix > 0.02:
            pos = left - 18.0 + ((self.t_mode * 0.95) % 1.0) * (length + 36.0)
            out["glow"] = (pos, cy, 0.95 * self.proc_mix * a, left, length)

        grown = max(0.0, min(1.0, 1.0 - (self.target_width - w) / 40.0))
        la = self.lock_mix * ink_live * a * grown
        if la > 0.02:
            lx = x + PAD - 2
            hint = max(0.0, min(1.0, (2.6 - self.t_mode) / 0.35)) if self.mode == LOCK else 0.0
            if hint > 0.02:
                out["hint"] = (lx, cy, f"tap {self.key_glyph} to end", 0.70 * la * hint)
            if hint < 0.5:
                secs = int(max(0.0, self.t - self.rec_started))
                out["timer"] = (lx, cy, f"{secs // 60}:{secs % 60:02d}", la * (1.0 - 2.0 * hint))
        return out

    def message(self, x, y, w, h, a):
        """(dot_x, cy, dot_rgb, text_x, text, alpha) for a one-line message."""
        cy = y + h / 2.0
        return (x + PAD - 2, cy, self.msg_color, x + PAD - 2 + 6 + 9, self.msg, a)
