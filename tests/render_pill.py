"""Render pill frames offscreen: python tests/render_pill.py <outdir>
Writes one contact sheet per background so states and motion can be reviewed."""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from AppKit import NSApplication, NSColor, NSBitmapImageRep, NSGraphicsContext, NSGradient
from Foundation import NSMakeRect, NSMakeSize
import indicator as ind
NSApplication.sharedApplication()
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
SCALE = 2

def voice(t):   # synthetic speech envelope: syllables with pauses
    syl = max(0.0, math.sin(t * 9.0)) ** 1.5 * (0.55 + 0.45 * math.sin(t * 2.3 + 1.0))
    return 0.0 if (t % 3.2) > 2.6 else min(1.0, 0.15 + 0.8 * syl)

def run(script, sample_times, dark=False):
    """script: list of (time, fn(view)). Returns {t: (view snapshot image rep)}"""
    v = ind.PillView.alloc().initWithFrame_(NSMakeRect(0, 0, ind.WIN_W, ind.WIN_H)); v.solid = True; v.m.dark = dark
    frames = {}; t = 0.0; dt = 1 / 60.0; script = list(script); samples = sorted(sample_times); k = 0
    while samples:
        while script and script[0][0] <= t + 1e-9: script.pop(0)[1](v.m)
        if v.m.mode in (ind.REC, ind.LOCK) and k % 2 == 0: v.m.push_levels([voice(t)])
        v.m.step(dt); t += dt; k += 1
        if t >= samples[0] - 1e-9:
            rep = v.bitmapImageRepForCachingDisplayInRect_(v.bounds())
            rep.setSize_(v.bounds().size); v.cacheDisplayInRect_toBitmapImageRep_(v.bounds(), rep)
            frames[samples.pop(0)] = (rep, v.m.mode, round(v.m.width), round(v.m.alpha, 2)); 
    return frames

def sheet(name, rows, bg):
    """rows: list of (label, [(rep, caption)])"""
    cols = max(len(r[1]) for r in rows); cw, ch = ind.WIN_W * 0.80, ind.WIN_H
    W, H = int(cols * cw), int(len(rows) * (ch + 16))
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(None, W * SCALE, H * SCALE, 8, 4, True, False, "NSCalibratedRGBColorSpace", 0, 0)
    rep.setSize_(NSMakeSize(W, H))
    ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep); NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.setCurrentContext_(ctx)
    if bg == "light": c1, c2 = NSColor.colorWithSRGBRed_green_blue_alpha_(.96,.96,.97,1), NSColor.colorWithSRGBRed_green_blue_alpha_(.82,.86,.92,1)
    elif bg == "photo": c1, c2 = NSColor.colorWithSRGBRed_green_blue_alpha_(.95,.55,.35,1), NSColor.colorWithSRGBRed_green_blue_alpha_(.20,.35,.75,1)
    else: c1, c2 = NSColor.colorWithSRGBRed_green_blue_alpha_(.13,.14,.17,1), NSColor.colorWithSRGBRed_green_blue_alpha_(.05,.05,.07,1)
    NSGradient.alloc().initWithStartingColor_endingColor_(c1, c2).drawInRect_angle_(NSMakeRect(0, 0, W, H), 20)
    for ri, (label, cells) in enumerate(rows):
        y = H - (ri + 1) * (ch + 16)
        for ci, (r, cap) in enumerate(cells):
            r.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(NSMakeRect(ci * cw - (ind.WIN_W - cw) / 2, y + 12, ind.WIN_W, ind.WIN_H), NSMakeRect(0, 0, 0, 0), 2, 1.0, True, None)
            ind._text(f"{label} {cap}", 9, 0.0, NSColor.grayColor()).drawAtPoint_((ci * cw + 6, y + 2))
    NSGraphicsContext.restoreGraphicsState()
    rep.representationUsingType_properties_(4, None).writeToFile_atomically_(f"{out}/{name}.png", True)

S = ind
for bg, dark in (("light", False), ("photo", False), ("dark", True)):
    hold  = run([(0, lambda v: v.set_mode(S.REC))], [0.05, 0.12, 0.3, 0.9, 1.5, 2.9], dark)
    lock  = run([(0, lambda v: v.set_mode(S.REC)), (0.5, lambda v: v.set_mode(S.LOCK))], [0.55, 0.65, 1.2, 2.9, 3.3, 8.0, 75.0], dark)
    proc  = run([(0, lambda v: v.set_mode(S.REC)), (1.5, lambda v: v.set_mode(S.PROC))], [1.5, 1.6, 1.75, 2.0, 2.3, 2.6], dark)
    msg   = run([(0, lambda v: v.set_mode(S.REC)), (1.0, lambda v: v.set_mode(S.PROC)), (1.6, lambda v: v.set_mode(S.MSG, "Didn't catch that")), (3.2, lambda v: v.set_mode(None))], [1.62, 1.7, 2.0, 3.25, 3.32, 3.6], dark)
    msg2  = run([(0, lambda v: v.set_mode(S.MSG, "Offline - saved, retry from the menu")), (1.0, lambda v: v.set_mode(S.MSG, "Copied last dictation", False))], [0.5, 1.5], dark)
    motion = run([(0, lambda v: v.set_mode(S.REC))], [1.00 + i / 30.0 for i in range(7)], dark)     # consecutive frames
    rows = [("hold", [(f[0], f"t={t}") for t, f in hold.items()]), ("motion", [(f[0], f"t={t:.2f}") for t, f in motion.items()]),
            ("lock", [(f[0], f"t={t}") for t, f in lock.items()]), ("thinking", [(f[0], f"t={t}") for t, f in proc.items()]),
            ("message", [(f[0], f"t={t}") for t, f in msg.items()]), ("message", [(f[0], f"t={t}") for t, f in msg2.items()])]
    sheet(f"pill_{bg}", rows, bg)
print("hold", [(t, f[1], f[2], f[3]) for t, f in hold.items()])
