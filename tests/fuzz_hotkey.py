"""
Fuzz the hotkey state machine: random events, invariants checked on every step.

  python tests/fuzz_hotkey.py [events]
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hotkey as H

N = int(sys.argv[1]) if len(sys.argv) > 1 else 500_000
rng = random.Random(3)
m = H.HotkeyMachine()
t = 0.0
recording = False            # what the app would be doing, driven only by actions
seen = {H.START: 0, H.FINISH: 0, H.CANCEL: 0, H.LOCK: 0}
EVENTS = ["key_down", "key_up", "other_key", "escape", "tick", "tick", "tick"]

for i in range(N):
    t += rng.choice([0.01, 0.05, 0.12, 0.2, 0.35, 0.5, 2.0, 30.0, 900.0])
    name = rng.choice(EVENTS)
    was = m.state
    action = getattr(m, name)(t)
    if action:
        seen[action] += 1
    where = f"step {i}: {name} in {was} -> {m.state}, action {action}"
    if action == H.START:
        assert not recording, "START while already recording | " + where
        recording = True
    elif action in (H.FINISH, H.CANCEL):
        assert recording, "stop without a recording | " + where
        recording = False
    elif action == H.LOCK:
        assert recording, "LOCK without a recording | " + where
    assert recording == m.recording, "app and machine disagree | " + where
    if name == "escape":
        assert m.state == H.IDLE, "Esc did not return to idle | " + where
    if name == "tick" and m.recording:
        assert t - m._t_start <= H.MAX_SECONDS, "recording outlived the safety stop | " + where

print(f"PASS {N} random events, actions {seen}")
