"""
Soak test of the real app object: hundreds of random gestures, no API calls.

  python tests/soak_app.py [gestures]

The microphone, the speech pipeline and the final paste are replaced with
fakes; everything else is the real app (hotkey handling, recording lifecycle,
background jobs, the pill). Gestures overlap on purpose: new dictations start
while earlier ones are still being processed.

Checks: every finished recording ends in exactly one outcome (typed, copied
or an error message), nothing is typed twice or out of thin air, the pill is
never hidden while work is in flight, the app ends idle, and the main thread
never stalls.
"""
import os
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="vt-soak-")
os.environ["HOME"] = HOME
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
real_out = sys.stdout

import json
import random
from collections import Counter
import time

import numpy as np

import config

os.makedirs(config.CONFIG_DIR, exist_ok=True)
with open(config.CONFIG_FILE, "w") as f:
    json.dump({"groq": "test", "deepgram": "test"}, f)

import app as A
import cleanup
import controller
import transcribe
import rumps
from PyObjCTools import AppHelper

N = int(sys.argv[1]) if len(sys.argv) > 1 else 150
rng = random.Random(5)
S = {"next_id": 1, "entered": [], "typed": [], "copied": [], "failed": 0, "in_flight": 0,
     "hidden_while_working": 0, "max_gap": 0.0, "mic_open": 0, "mic_max": 0}


class FakeAudio:
    """Stands in for the microphone; each recording carries its own id."""
    def __init__(self):
        self.dropped, self.error, self._on = 0, None, False

    def start(self):
        if not self._on:
            S["mic_open"] += 1
            S["mic_max"] = max(S["mic_max"], S["mic_open"])
        self._on = True
        return True

    def take_levels(self):
        return [rng.random()]

    def stop(self):
        if not self._on:
            return None
        self._on = False
        S["mic_open"] -= 1
        rid, S["next_id"] = S["next_id"], S["next_id"] + 1
        return np.full(16000, rid, dtype=np.int16)


def fake_transcribe(pcm, log=None):
    rid = int(pcm[0])
    S["entered"].append(rid)
    S["in_flight"] += 1
    time.sleep(rng.uniform(0.1, 1.6))
    roll = rng.random()
    if roll < 0.05:
        raise transcribe.NoSpeech("injected")
    if roll < 0.10:
        raise transcribe.TranscribeError("offline")
    if roll < 0.13:
        raise RuntimeError("injected crash")
    return f"take-{rid} |", "fake", 1.0, None


def fake_cleanup(raw, bundle="", log=None, alt=None):
    time.sleep(rng.uniform(0.05, 0.4))
    return raw


A.AudioCapture = FakeAudio
transcribe.transcribe = fake_transcribe
transcribe.warm = lambda: None
cleanup.cleanup = fake_cleanup
A.inject.insert = lambda text: (S["typed"].extend(text.split(" | ")), "captured")[1]
A.inject.copy_text = lambda text: (S["copied"].append(text), True)[1]
A.inject.frontmost_app = lambda: ""
A.DictumApp._install_monitors = lambda self: None
_apply = A.RecordingIndicator._apply
A.RecordingIndicator._apply = lambda self: (_apply(self), self._win.setAlphaValue_(0.0))   # invisible pill: real logic, nothing on screen
A.DictumApp._install_local_monitors = lambda self: None
A.updater.watch = lambda *a: None
A.Onboarding.show = lambda self, step=None: None
A._accessibility_trusted = lambda prompt: True

v = A.DictumApp()

_done = controller.Controller._done


def done(self, seq, result):
    S["in_flight"] -= 1
    S["failed"] += result[0] == "fail"
    _done(self, seq, result)


controller.Controller._done = done

OPT, FLAG = 58, 1 << 19


class Ev:
    def __init__(self, code, flags=0):
        self._c, self._f = code, flags

    def keyCode(self):
        return self._c

    def modifierFlags(self):
        return self._f


down = lambda: v._on_flags(Ev(OPT, FLAG))
up = lambda: v._on_flags(Ev(OPT, 0))
esc = lambda: v._on_key(Ev(53))
other = lambda: v._on_key(Ev(0))

GESTURES = {
    "hold":         lambda d: [(0, down), (d, up)],
    "lock":         lambda d: [(0, down), (.08, up), (.2, down), (.28, up), (.3 + d, down), (.38 + d, up)],
    "tap":          lambda d: [(0, down), (.1, up)],
    "shortcut":     lambda d: [(0, down), (.15, other), (.3, up)],
    "hold_esc":     lambda d: [(0, down), (d, esc), (d + .1, up)],
    "lock_esc":     lambda d: [(0, down), (.08, up), (.2, down), (.28, up), (.3 + d, esc)],
    "retry":        lambda d: [(0, lambda: v._retry_last(None))],
    "change_key":   lambda d: [(0, down), (d, lambda: v._refresh_menu()), (d + .2, up)],
}
WEIGHTS = [40, 25, 8, 8, 6, 5, 5, 3]

timeline, t = [], 1.0
counts = {}
for _ in range(N):
    name = rng.choices(list(GESTURES), WEIGHTS)[0]
    counts[name] = counts.get(name, 0) + 1
    steps = GESTURES[name](rng.uniform(0.4, 0.9))
    for dt, fn in steps:
        timeline.append((t + dt, fn, name))
    t += steps[-1][0] + rng.uniform(0.5, 0.9)      # past the double-tap window, often mid-processing
END = t + 6.0
timeline.sort(key=lambda x: x[0])

t0 = time.time()
last = [t0]
errors = []
slow = []


def pump(timer):
    now = time.time()
    S["max_gap"] = max(S["max_gap"], now - last[0])
    last[0] = now
    rel = now - t0
    while timeline and timeline[0][0] <= rel:
        _, fn, gname = timeline.pop(0)
        c0 = time.time()
        try:
            fn()
        except Exception as e:
            errors.append(repr(e))
        slow.append((time.time() - c0, gname))
    if v._pill is not None:
        idle = not v.ctl.recording
        if S["in_flight"] > 0 and idle and v._pill._view.m.mode is None:
            S["hidden_while_working"] += 1
    if rel > END:
        report()


def report():
    typed = [int(x.strip(" |").split("-")[1]) for x in S["typed"] if x.strip(" |")]
    copied = [int(x.strip(" |").split("-")[1]) for x in S["copied"]]
    first = [x for i, x in enumerate(typed) if x not in typed[:i]]     # a retry repeats an old take
    entered = S["entered"]
    outcomes = len(typed) + len(copied) + S["failed"]
    log = open(config.LOG_FILE).read()
    checks = [
        ("every recording has exactly one outcome", outcomes == len(entered) and S["in_flight"] == 0),
        ("nothing typed twice or from thin air", not (Counter(typed + copied) - Counter(entered))),
        ("typed in the order spoken", first == sorted(first)),
        ("nothing left on the clipboard instead of typed", not copied),
        ("pill never hidden while working", S["hidden_while_working"] == 0),
        ("app idle at the end", not v.ctl.recording and not v.ctl.working and not v._pill.visible),
        ("one microphone stream at most", S["mic_max"] <= 1 and S["mic_open"] == 0),
        ("no handler errors", not errors and "hotkey error" not in log and "key error" not in log),
        ("main thread never stalled (max gap %.0f ms)" % (S["max_gap"] * 1000), S["max_gap"] < 0.25),
    ]
    bad = 0
    print(f"{N} gestures {counts}", file=real_out)
    print(f"recordings processed {len(entered)}: typed {len(typed)}, copied {len(copied)}, "
          f"errors shown {S['failed']}", file=real_out)
    for name, ok in checks:
        bad += not ok
        print("PASS" if ok else "FAIL", name, file=real_out)
    if S["hidden_while_working"]:
        print(f"   pill hidden during work on {S['hidden_while_working']} frames", file=real_out)
    if first != sorted(first):
        print("   order:", typed[:40], file=real_out)
    print("   slowest handler calls:", [(round(a * 1000), b) for a, b in sorted(slow, reverse=True)[:4]], file=real_out)
    if errors:
        print("   errors:", errors[:3], file=real_out)
    real_out.flush()
    os._exit(1 if bad else 0)


tm = rumps.Timer(pump, 0.02)
tm.start()
AppHelper.runEventLoop()
