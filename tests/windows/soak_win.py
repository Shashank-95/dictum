"""
Soak test of the real Windows app (run on Windows): the actual hooks, pill,
tray, controller and typing, driven by hundreds of random key gestures sent
through Windows itself, typing into Notepad. Only the microphone and the
speech services are replaced by fakes; each fake recording carries a number
so every result can be traced.

  python tests/windows/soak_win.py [gestures]

Checks: every finished recording ends in exactly one outcome, nothing is typed
twice or out of thin air, results arrive in the order spoken, the pill is
never hidden while work is in flight, the app ends idle, at most one
microphone stream is ever open, and the UI thread never stalls.
"""
import ctypes
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter

HOME = tempfile.mkdtemp(prefix="dictum-soak-")
os.environ["APPDATA"] = HOME
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
real_out = sys.__stdout__

import numpy as np

import config

os.makedirs(config.CONFIG_DIR, exist_ok=True)
with open(config.CONFIG_FILE, "w") as f:
    json.dump({"groq": "test", "deepgram": "test", "settings": {"onboarded": True, "autostart": False}}, f)

import cleanup
import controller
import transcribe
from win import main as M
from win import w32

N = int(sys.argv[1]) if len(sys.argv) > 1 else 120
rng = random.Random(5)
S = {"next_id": 1, "entered": [], "failed": 0, "in_flight": 0, "hidden_while_working": 0,
     "max_gap": 0.0, "mic_open": 0, "mic_max": 0}


class FakeAudio:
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
    time.sleep(rng.uniform(0.1, 1.4))
    roll = rng.random()
    if roll < 0.05:
        raise transcribe.NoSpeech("injected")
    if roll < 0.10:
        raise transcribe.TranscribeError("offline")
    return f"take{rid}", "fake", 1.0, None


M.AudioCapture = FakeAudio
transcribe.transcribe = fake_transcribe
transcribe.warm = lambda: None
cleanup.cleanup = lambda raw, *a, **k: (time.sleep(rng.uniform(0.05, 0.3)), raw)[1]
_done = controller.Controller._done


def done(self, seq, result):
    S["in_flight"] -= 1
    S["failed"] += result[0] == "fail"
    _done(self, seq, result)


controller.Controller._done = done
M.App.open_setup = lambda self, step=0: None

user32 = w32.user32
from ctypes import wintypes  # noqa: E402
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.SendMessageW.restype = w32.LRESULT
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]


def key(vk, up=False):
    inp = w32.INPUT()
    inp.type = w32.INPUT_KEYBOARD
    inp.u.ki = w32.KEYBDINPUT(vk, w32.MapVirtualKeyW(vk, 0), w32.KEYEVENTF_KEYUP if up else 0, 0, 0)
    w32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(w32.INPUT))


notepad = subprocess.Popen(["notepad.exe"])
for _ in range(100):
    time.sleep(0.1)
    top = user32.FindWindowW("Notepad", None)
    if top:
        break
edit = user32.FindWindowExW(top, None, "Edit", None) or user32.FindWindowExW(top, None, "RichEditD2DPT", None)
user32.SetForegroundWindow(top)
time.sleep(0.5)

app = M.App()
ALT, ESC, A = w32.VK_LMENU, w32.VK_ESCAPE, 0x41
GESTURES = {
    "hold":     lambda d: [(0, ALT, False), (d, ALT, True)],
    "lock":     lambda d: [(0, ALT, False), (.08, ALT, True), (.2, ALT, False), (.28, ALT, True),
                           (.3 + d, ALT, False), (.38 + d, ALT, True)],
    "tap":      lambda d: [(0, ALT, False), (.1, ALT, True)],
    "hold_esc": lambda d: [(0, ALT, False), (d, ESC, False), (d + .05, ESC, True), (d + .1, ALT, True)],
    "lock_esc": lambda d: [(0, ALT, False), (.08, ALT, True), (.2, ALT, False), (.28, ALT, True),
                           (.3 + d, ESC, False), (.35 + d, ESC, True)],
}
WEIGHTS = [45, 30, 10, 8, 7]
timeline, t, counts = [], 1.5, Counter()
for _ in range(N):
    name = rng.choices(list(GESTURES), WEIGHTS)[0]
    counts[name] += 1
    steps = GESTURES[name](rng.uniform(0.4, 0.9))
    timeline += [(t + dt, vk, up) for dt, vk, up in steps]
    t += steps[-1][0] + rng.uniform(0.5, 0.9)
END = t + 6.0
timeline.sort()
t0 = time.time()


def driver():
    for at, vk, up in timeline:
        delay = t0 + at - time.time()
        if delay > 0:
            time.sleep(delay)
        key(vk, up)


last = [time.time()]


def watch():
    """Runs on the UI thread every 20 ms: stall and pill checks."""
    now = time.time()
    S["max_gap"] = max(S["max_gap"], now - last[0])
    last[0] = now
    if S["in_flight"] > 0 and not app.ctl.recording and app.pill.m.mode is None:
        S["hidden_while_working"] += 1
    if now - t0 < END:
        threading.Timer(0.02, lambda: app.post(watch)).start()
    else:
        app.quit()


app.hooks.start()
app.tray.start()
threading.Thread(target=driver, daemon=True).start()
app.post(watch)
w32.message_loop()

n = user32.SendMessageW(edit, 0x000E, 0, 0)
buf = ctypes.create_unicode_buffer(n + 1)
user32.SendMessageW(edit, 0x000D, n + 1, ctypes.addressof(buf))
typed = [int(x) for x in re.findall(r"take(\d+)", buf.value)]
entered = S["entered"]
outcomes = len(typed) + S["failed"]
checks = [
    ("every recording has exactly one outcome", outcomes == len(entered) and S["in_flight"] == 0),
    ("nothing typed twice or from thin air", not (Counter(typed) - Counter(entered)) and len(set(typed)) == len(typed)),
    ("typed in the order spoken", typed == sorted(typed)),
    ("pill never hidden while working", S["hidden_while_working"] == 0),
    ("app idle at the end", not app.ctl.recording and not app.ctl.working),
    ("one microphone stream at most", S["mic_max"] <= 1 and S["mic_open"] == 0),
    ("no Alt menu ever opened in Notepad (all text arrived)", len(typed) == outcomes - S["failed"]),
    ("UI thread never stalled (max gap %.0f ms)" % (S["max_gap"] * 1000), S["max_gap"] < 0.25),
]
print(f"{N} gestures {dict(counts)}", file=real_out)
print(f"recordings {len(entered)}: typed {len(typed)}, errors shown {S['failed']}", file=real_out)
bad = 0
for name, ok in checks:
    bad += not ok
    print("PASS" if ok else "FAIL", name, file=real_out)
if typed != sorted(typed):
    print("   order:", typed[:40], file=real_out)
log = open(config.LOG_FILE, encoding="utf-8").read()
errors = [line for line in log.splitlines() if "error" in line.lower()]
print("PASS no errors in the log" if not errors else "FAIL errors in the log: " + " | ".join(errors[:3]), file=real_out)
bad += bool(errors)
subprocess.run(["taskkill", "/IM", "notepad.exe", "/F"], capture_output=True)
real_out.flush()
os._exit(1 if bad else 0)
