"""
Renders the Windows pill frame by frame (no Windows needed) with the same
scripted voice as tests/render_pill.py, into contact sheets.

  python tests/windows/render_win_pill.py out_dir [scale]
"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from PIL import Image, ImageDraw

import pill_model as pm
from win.pill_render import Renderer, font, measure

out = sys.argv[1]
scale = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
os.makedirs(out, exist_ok=True)


def voice(t):   # synthetic speech envelope: syllables with pauses (same as the Mac test)
    syl = max(0.0, math.sin(t * 9.0)) ** 1.5 * (0.55 + 0.45 * math.sin(t * 2.3 + 1.0))
    return 0.0 if (t % 3.2) > 2.6 else min(1.0, 0.15 + 0.8 * syl)


def run(script, samples, dark):
    m = pm.PillModel(measure)
    m.dark = dark
    m.key_glyph = "Alt"
    r = Renderer(scale)
    frames, t, dt, k = {}, 0.0, 1 / 60.0, 0
    script, samples = list(script), sorted(samples)
    timing = []
    while samples:
        while script and script[0][0] <= t + 1e-9:
            script.pop(0)[1](m)
        if m.mode in (pm.REC, pm.LOCK) and k % 2 == 0:
            m.push_levels([voice(t)])
        m.step(dt)
        t += dt
        k += 1
        if t >= samples[0] - 1e-9:
            t0 = time.perf_counter()
            img = r.render(m)
            timing.append(time.perf_counter() - t0)
            frames[samples.pop(0)] = img
    return frames, timing


def sheet(name, rows, bg):
    cw, ch = int(pm.WIN_W * scale * 0.8), int(pm.WIN_H * scale)
    cols = max(len(r[1]) for r in rows)
    W, H = cw * cols, (ch + 18) * len(rows)
    canvas = Image.new("RGBA", (W, H), bg)
    d = ImageDraw.Draw(canvas)
    for ri, (label, cells) in enumerate(rows):
        for ci, (img, cap) in enumerate(cells):
            if img is not None:
                canvas.alpha_composite(img, (int(ci * cw - (pm.WIN_W * scale - cw) / 2), ri * (ch + 18)))
            d.text((ci * cw + 6, ri * (ch + 18) + ch + 2), f"{label} {cap}", fill=(120, 120, 120, 255),
                   font=font("regular", 11))
    canvas.convert("RGB").save(f"{out}/{name}.png")


all_timing = []
for bg_name, dark, bg in (("light", False, (231, 234, 240, 255)), ("dark", True, (30, 31, 36, 255))):
    S = pm
    hold, t1 = run([(0, lambda m: m.set_mode(S.REC))], [0.05, 0.12, 0.3, 0.9, 1.5, 2.9], dark)
    motion, t2 = run([(0, lambda m: m.set_mode(S.REC))], [1.00 + i / 30.0 for i in range(7)], dark)
    lock, t3 = run([(0, lambda m: m.set_mode(S.REC)), (0.5, lambda m: m.set_mode(S.LOCK))], [0.55, 0.65, 1.2, 2.9, 3.3, 8.0, 75.0], dark)
    proc, t4 = run([(0, lambda m: m.set_mode(S.REC)), (1.5, lambda m: m.set_mode(S.PROC))], [1.5, 1.6, 1.75, 2.0, 2.3, 2.6], dark)
    msg, t5 = run([(0, lambda m: m.set_mode(S.REC)), (1.0, lambda m: m.set_mode(S.PROC)),
                   (1.6, lambda m: m.set_mode(S.MSG, "Didn't catch that")), (3.2, lambda m: m.set_mode(None))],
                  [1.62, 1.7, 2.0, 3.25, 3.32, 3.6], dark)
    msg2, t6 = run([(0, lambda m: m.set_mode(S.MSG, "Offline - saved, retry from the menu")),
                    (1.0, lambda m: m.set_mode(S.MSG, "Copied last dictation", False))], [0.5, 1.5], dark)
    all_timing += t1 + t2 + t3 + t4 + t5 + t6
    rows = [("hold", [(f, f"t={t}") for t, f in hold.items()]), ("motion", [(f, f"t={t:.2f}") for t, f in motion.items()]),
            ("lock", [(f, f"t={t}") for t, f in lock.items()]), ("thinking", [(f, f"t={t}") for t, f in proc.items()]),
            ("message", [(f, f"t={t}") for t, f in msg.items()]), ("message", [(f, f"t={t}") for t, f in msg2.items()])]
    sheet(f"win_pill_{bg_name}", rows, bg)
all_timing.sort()
print(f"render time per frame: median {all_timing[len(all_timing) // 2] * 1000:.1f} ms, "
      f"worst {all_timing[-1] * 1000:.1f} ms at scale {scale}")
