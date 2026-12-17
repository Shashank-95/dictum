"""
Drives the real setup window offscreen: page <-> Mac bridge, clipboard pick-up,
smart paste and the live key check (with made-up keys, which the providers
reject, so nothing is ever saved). The clipboard is restored afterwards.

  python tests/test_setup_window.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
real_out = sys.stdout

from AppKit import NSApplication, NSPasteboard, NSPasteboardItem, NSPasteboardTypeString
from PyObjCTools import AppHelper

import config
import onboarding

NSApplication.sharedApplication()
FAKE_GROQ = "gsk_" + "Zz9" * 17 + "q"
FAKE_DG = "ab" * 20
pb = NSPasteboard.generalPasteboard()
saved = [{t: it.dataForType_(t) for t in it.types()} for it in (pb.pasteboardItems() or [])]   # everything, not only text
saved_count = len(saved)


def restore():
    pb.clearContents()
    objs = []
    for item in saved:
        it = NSPasteboardItem.alloc().init()
        for t, d in item.items():
            if d is not None:
                it.setData_forType_(d, t)
        objs.append(it)
    if objs:
        pb.writeObjects_(objs)
before = {k: config.get_key(k) for k in ("groq", "deepgram")}

calls = []
o = onboarding.Onboarding(log=lambda m: calls.append(("log", m)))
_js = o._js
o._js = lambda code: (calls.append(("js", code)), _js(code))[1]
o._build()
o._win.setAlphaValue_(0.0)                 # fully transparent: never seen on screen
o._win.setIgnoresMouseEvents_(True)
o._win.orderBack_(None)

results = {}
dom = {}


def read_dom(key, expr):
    o._web.evaluateJavaScript_completionHandler_(expr, lambda v, e: dom.__setitem__(key, v))


def copy(text):
    pb.clearContents()
    pb.setString_forType_(text, NSPasteboardTypeString)


def js_has(fragment):
    return any(kind == "js" and fragment in c for kind, c in calls)


steps = [
    (1.5, lambda: o._web.evaluateJavaScript_completionHandler_("dictum.update({mic:true,ax:true}); go(2)", None)),
    (2.3, lambda: results.__setitem__("page told the Mac it is on the Groq step", o._step == 2)),
    (2.4, lambda: copy("gsk_...a1B2")),
    (2.5, o._watch_clipboard),
    (2.8, lambda: results.__setitem__("masked key copy explained", js_has('"kind": "masked"'))),
    (2.9, lambda: read_dom("masked", "document.getElementById('msg-groq').innerText")),
    (3.2, lambda: copy(FAKE_GROQ)),
    (3.3, o._watch_clipboard),
    (3.4, lambda: results.__setitem__("copied Groq key picked up and checked", js_has('"checking": "groq"'))),
    (10.5, lambda: results.__setitem__("made-up Groq key rejected by Groq", js_has('"service": "groq", "result": "bad"'))),
    (10.6, lambda: read_dom("bad", "document.getElementById('msg-groq').innerText")),
    (10.8, lambda: o._paste("groq", "  Bearer " + FAKE_DG + "\n")),
    (10.9, lambda: results.__setitem__("Deepgram key pasted in Groq box routed to Deepgram", js_has('"checking": "deepgram"'))),
    (18.0, lambda: results.__setitem__("made-up Deepgram key rejected by Deepgram", js_has('"service": "deepgram", "result": "bad"'))),
    (18.1, lambda: o._paste("groq", FAKE_GROQ[:25])),
    (18.2, lambda: results.__setitem__("cut-short key explained", js_has('"kind": "short"'))),
    (18.3, lambda: o._web.evaluateJavaScript_completionHandler_("go(1)", None)),
    (18.8, lambda: copy(FAKE_GROQ)),
    (18.9, o._watch_clipboard),
    (19.0, lambda: results.__setitem__("clipboard ignored outside the key steps",
                                       sum(1 for k, c in calls if k == "js" and '"checking": "groq"' in c) == 1)),
    (19.2, lambda: report()),
]


def report():
    restore()
    after = {k: config.get_key(k) for k in ("groq", "deepgram")}
    results["your saved keys untouched"] = after == before
    now = [{t: it.dataForType_(t) for t in it.types()} for it in (pb.pasteboardItems() or [])]
    results["clipboard restored exactly"] = len(now) == saved_count and all(
        set(a) == set(b) and all(a[k] == b[k] for k in a) for a, b in zip(now, saved))
    bad = 0
    for name, ok in results.items():
        bad += not ok
        print("PASS" if ok else "FAIL", name, file=real_out)
    print("   masked message shown:", repr(dom.get("masked", ""))[:150], file=real_out)
    print("   rejected message shown:", repr(dom.get("bad", ""))[:150], file=real_out)
    real_out.flush()
    os._exit(1 if bad else 0)


t0 = time.time()


def pump():
    now = time.time() - t0
    while steps and steps[0][0] <= now:
        steps.pop(0)[1]()
    AppHelper.callLater(0.05, pump)


AppHelper.callLater(0.05, pump)
AppHelper.runEventLoop()
