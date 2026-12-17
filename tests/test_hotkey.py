import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hotkey import HotkeyMachine, START, FINISH, CANCEL, LOCK, IDLE, LOCKED, MAX_SECONDS
def run(events):
    m = HotkeyMachine(); out = []
    for name, t in events:
        a = getattr(m, name)(t)
        if a: out.append(a)
    return out, m.state
checks = {
 "hold then release types": (run([("key_down",0),("tick",.5),("key_up",2.0)]), ([START, FINISH], IDLE)),
 "lone quick tap is discarded": (run([("key_down",0),("key_up",.1),("tick",.3),("tick",.6)]), ([START, CANCEL], IDLE)),
 "double tap locks, tap finishes": (run([("key_down",0),("key_up",.1),("key_down",.3),("key_up",.4),("tick",5),("tick",60),("key_down",61),("key_up",61.1)]), ([START, LOCK, FINISH], IDLE)),
 "locked survives typing keys": (run([("key_down",0),("key_up",.1),("key_down",.3),("key_up",.4),("other_key",3)]), ([START, LOCK], LOCKED)),
 "esc cancels lock": (run([("key_down",0),("key_up",.1),("key_down",.3),("key_up",.4),("escape",9)]), ([START, LOCK, CANCEL], IDLE)),
 "option+arrow shortcut cancels": (run([("key_down",0),("other_key",.15),("key_up",.4)]), ([START, CANCEL], IDLE)),
 "esc cancels hold": (run([("key_down",0),("escape",1),("key_up",1.2)]), ([START, CANCEL], IDLE)),
 "slow second tap is a new hold": (run([("key_down",0),("key_up",.1),("tick",.6),("key_down",1.0),("key_up",3.0)]), ([START, CANCEL, START, FINISH], IDLE)),
 "forgotten lock auto-finishes": (run([("key_down",0),("key_up",.1),("key_down",.3),("key_up",.4),("tick",MAX_SECONDS+1)]), ([START, LOCK, FINISH], IDLE)),
}
bad = 0
for name, (got, want) in checks.items():
    ok = got == want; bad += not ok
    print("PASS" if ok else "FAIL", name, "" if ok else f"got {got} want {want}")
sys.exit(bad)
