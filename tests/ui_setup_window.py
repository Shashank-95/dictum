"""
Layout QA of the real setup window (WebKit, invisible): every step and every
key state, including the longest messages. For each state it checks that
nothing runs into the buttons, nothing needs a scrollbar, and nothing spills
sideways, and saves a picture to dist/ui/ for a look.

  python tests/ui_setup_window.py [height]     (default 760; 640 checks short screens)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
real_out = sys.stdout
from AppKit import NSApplication, NSBitmapImageRep, NSPNGFileType
from PyObjCTools import AppHelper

import keys
import onboarding

NSApplication.sharedApplication()
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dist", "ui")
os.makedirs(OUT, exist_ok=True)

o = onboarding.Onboarding()
o._js = lambda code: None                     # the test drives the page itself; no live state pushes
o._tick = lambda: None
o._build()
if len(sys.argv) > 1:                         # a short screen: same window, less height
    o._win.setContentSize_((640.0, float(sys.argv[1])))
o._win.setAlphaValue_(0.0)
o._win.setIgnoresMouseEvents_(True)
o._win.orderBack_(None)

none = {"mic": False, "ax": False, "groq": False, "deepgram": False}
allset = {"mic": True, "ax": True, "groq": True, "deepgram": True}
ready = {"mic": True, "ax": True, "groq": False, "deepgram": False}
longest_note = max((keys.diagnose(s, x)[1] for s in ("groq", "deepgram")
                    for x in ("gsk_...a1B2", "gsk_abc", "hello", "abcdef0123456789abcd")), key=len)


def st(**kw):
    return json.dumps(kw)


# (name, step, javascript to run after resetting the page)
STATES = [
    ("1-mic", 0, f"update({st(**none)})"),
    ("1-mic-waiting", 0, f"update({st(**none)}); askMic()"),
    ("1-mic-denied", 0, f"update({st(**none, mic_checked=True)})"),
    ("1-mic-ok", 0, f"update({st(**dict(none, mic=True))})"),
    ("2-ax", 1, f"update({st(**dict(none, mic=True))})"),
    ("2-ax-waiting", 1, f"update({st(**dict(none, mic=True))}); askAx()"),
    ("2-ax-ok", 1, f"update({st(**dict(none, mic=True, ax=True))})"),
]
for svc, step in (("groq", 2), ("deepgram", 3)):
    other = "deepgram" if svc == "groq" else "groq"
    STATES += [
        (f"{step + 1}-{svc}-waiting", step, f"update({st(**ready)})"),
        (f"{step + 1}-{svc}-checking", step, f"update({st(**ready, checking=svc)})"),
        (f"{step + 1}-{svc}-ok-auto", step, f"update({st(**dict(ready, **{svc: True}), tested={'service': svc, 'result': 'ok', 'auto': True})})"),
        (f"{step + 1}-{svc}-ok-moved", step, f"update({st(**dict(ready, **{svc: True}), tested={'service': svc, 'result': 'ok', 'auto': False, 'moved': True})})"),
        (f"{step + 1}-{svc}-bad-new", step, f"update({st(**ready, tested={'service': svc, 'result': 'bad'})})"),
        (f"{step + 1}-{svc}-bad-replacing", step, f"update({st(**dict(ready, **{svc: True}))}); update({st(tested={'service': svc, 'result': 'bad'})})"),
        (f"{step + 1}-{svc}-offline", step, f"update({st(**ready, tested={'service': svc, 'result': 'offline'})})"),
        (f"{step + 1}-{svc}-store", step, f"update({st(**ready, tested={'service': svc, 'result': 'store'})})"),
        (f"{step + 1}-{svc}-masked", step, f"update({st(**ready, note={'service': svc, 'kind': 'masked', 'text': keys.diagnose(svc, 'gsk_...a1B2')[1]})})"),
        (f"{step + 1}-{svc}-longest-note-manual", step, f"update({st(**ready, note={'service': svc, 'kind': 'unknown', 'text': longest_note})})"),
        (f"{step + 1}-{svc}-manual-open", step, f"update({st(**ready)}); manual('{svc}')"),
        (f"{step + 1}-{svc}-other-connected", step, f"update({st(**dict(ready, **{other: True}))})"),
    ]
STATES += [("5-try", 4, f"update({st(**allset)})")]

CHECK = """(() => {
  const sec = document.querySelector('section.on'), body = sec.querySelector('.body'), foot = sec.querySelector('.foot');
  const fr = foot.getBoundingClientRect(), br = body.getBoundingClientRect();
  let lowest = 0, widest = 0, clipped = [];
  body.querySelectorAll('*').forEach(e => { const r = e.getBoundingClientRect();
    if (r.width && r.height && getComputedStyle(e).display !== 'none') { lowest = Math.max(lowest, r.bottom); widest = Math.max(widest, r.right);
      if (e.children.length === 0 && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible') clipped.push(e.className || e.tagName); } });
  const btns = [...foot.querySelectorAll('button')].filter(b => getComputedStyle(b).display !== 'none').map(b => b.getBoundingClientRect());
  let touching = false; for (let i = 0; i < btns.length; i++) for (let j = i + 1; j < btns.length; j++)
    if (btns[i].right > btns[j].left - 4 && btns[j].right > btns[i].left - 4) touching = true;
  return JSON.stringify({scrolls: body.scrollHeight > body.clientHeight + 1, intoFoot: lowest > fr.top - 2,
    sideways: document.documentElement.scrollWidth > innerWidth || widest > innerWidth, clipped, touching,
    room: Math.round(fr.top - lowest)});
})()"""

results, idx = [], [0]


def snapshot(name, cb):
    def done(image, err):
        if image is not None:
            rep = NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
            rep.representationUsingType_properties_(NSPNGFileType, None).writeToFile_atomically_(f"{OUT}/{name}.png", True)
        cb()
    o._web.takeSnapshotWithConfiguration_completionHandler_(None, done)


def run_next():
    if idx[0] >= len(STATES):
        return finish()
    name, step, code = STATES[idx[0]]
    idx[0] += 1
    reset = "painted={groq:null,deepgram:null}; state={mic:false,ax:false,groq:false,deepgram:false};" \
            "document.querySelectorAll('.manual').forEach(m=>m.classList.remove('on'));" \
            "document.querySelectorAll('.catch').forEach(c=>c.className='catch');"
    o._web.evaluateJavaScript_completionHandler_(f"{reset} go({step}); clearTimeout(advanceTimer); {code}; clearTimeout(advanceTimer);", None)

    def measure():
        def got(value, err):
            r = json.loads(value) if value else {"error": str(err)}
            results.append((name, r))
            snapshot(name, lambda: AppHelper.callLater(0.05, run_next))
        o._web.evaluateJavaScript_completionHandler_(CHECK, got)
    AppHelper.callLater(0.4, measure)          # after the entrance animation


def finish():
    bad = 0
    for name, r in results:
        problems = [k for k in ("scrolls", "intoFoot", "sideways", "touching") if r.get(k)] + (["clipped"] if r.get("clipped") else []) + (["error"] if "error" in r else [])
        bad += bool(problems)
        print(f"{'PASS' if not problems else 'FAIL'} {name:34s} spare {r.get('room', '?'):>4}px  {' '.join(problems)}", file=real_out)
    print(f"\n{len(results)} states, {bad} with problems. Pictures in dist/ui/", file=real_out)
    real_out.flush()
    os._exit(1 if bad else 0)


# An invisible window gets its animations paused by macOS, which would freeze
# each step on the first frame of its fade-in. Switch animations off here.
AppHelper.callLater(1.2, lambda: o._web.evaluateJavaScript_completionHandler_(
    "const s=document.createElement('style');s.textContent='*{animation:none!important;transition:none!important}';document.head.appendChild(s)", None))
AppHelper.callLater(1.5, run_next)
AppHelper.runEventLoop()
