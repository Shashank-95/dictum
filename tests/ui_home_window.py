"""
The real Home window on the Mac (WKWebView), invisible, against a throwaway
Dictum folder of sample dictations. Checks the page and the app talk to each
other both ways, that playing, copying, retrying, the dictionary and settings
work through the real bridge, that nothing spills sideways at the smallest
window size, and saves pictures to dist/ui/home-*.png.

The recordings it plays are silent, and your clipboard is put back exactly.

  python tests/ui_home_window.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
real_out = sys.stdout

import home_harness  # noqa: E402  (a throwaway HOME, sample data, a fake retry)
from AppKit import (NSApplication, NSBitmapImageRep, NSPasteboard, NSPasteboardItem,  # noqa: E402
                    NSPNGFileType)
from PyObjCTools import AppHelper  # noqa: E402

import dictionary  # noqa: E402
import home_window  # noqa: E402
import library  # noqa: E402
import transcribe  # noqa: E402

import numpy as np  # noqa: E402

NSApplication.sharedApplication()
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dist", "ui")
os.makedirs(OUT, exist_ok=True)

home_harness.seed()
silent = transcribe.to_wav(np.zeros(int(16000 * 1.2), dtype=np.int16))
for day, _n in library.days():
    for r in library.entries(day):
        if r["audio"]:
            with open(library.audio_path(r["id"]), "wb") as f:
                f.write(silent)                        # nothing audible ever plays


# -- the clipboard, saved and put back exactly ---------------------------------------------
pb = NSPasteboard.generalPasteboard()
saved = []
for item in pb.pasteboardItems() or []:
    saved.append({str(t): item.dataForType_(t) for t in item.types()})


def restore_clipboard():
    pb.clearContents()
    items = []
    for kinds in saved:
        it = NSPasteboardItem.alloc().init()
        for t, data in kinds.items():
            if data is not None:
                it.setData_forType_(data, t)
        items.append(it)
    if items:
        pb.writeObjects_(items)
    now = [{str(t): pb.pasteboardItems()[i].dataForType_(t) for t in pb.pasteboardItems()[i].types()}
           for i in range(len(pb.pasteboardItems() or []))]
    return [{k: bytes(v) for k, v in d.items() if v is not None} for d in now] == \
           [{k: bytes(v) for k, v in d.items() if v is not None} for d in saved]


opened = []
home = home_window.HomeWindow("/tmp/not-an-app", lambda step: opened.append(step), lambda name: opened.append(("changed", name)),
                              log=lambda m: None)
home.show("history")
home._win.setAlphaValue_(0.0)
home._win.setIgnoresMouseEvents_(True)
home._win.orderBack_(None)
home._win.setContentSize_((1000.0, 700.0))

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f"   ({detail})" if detail and not ok else ""), file=real_out, flush=True)


def js(code, cb):
    def done(value, err):
        cb(json.loads(value) if isinstance(value, str) and value[:1] in "[{\"" else value, err)
    home._web.evaluateJavaScript_completionHandler_(code, done)


def snap(name, cb):
    def done(image, err):
        if image is not None:
            rep = NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
            rep.representationUsingType_properties_(NSPNGFileType, None).writeToFile_atomically_(f"{OUT}/home-{name}.png", True)
        cb()
    home._web.takeSnapshotWithConfiguration_completionHandler_(None, done)


LAYOUT = """JSON.stringify({sideways: document.documentElement.scrollWidth > innerWidth + 1,
  overflow: [...document.querySelectorAll('.view.on *')].filter(e => { const r = e.getBoundingClientRect();
     return r.width && r.right > innerWidth + 1 && getComputedStyle(e).position !== 'fixed'; }).map(e => e.className || e.tagName).slice(0, 5)})"""

steps = []


def step(delay):
    def wrap(fn):
        steps.append((delay, fn))
        return fn
    return wrap


def run(i=0):
    if i >= len(steps):
        return finish()
    delay, fn = steps[i]
    AppHelper.callLater(delay, lambda: fn(lambda: run(i + 1)))


@step(1.5)
def no_animation(next_):
    js("const s=document.createElement('style');s.textContent='*{animation:none!important;transition:none!important}';"
       "document.head.appendChild(s); 'ok'", lambda v, e: next_())


@step(0.6)
def history_loaded(next_):
    def got(v, e):
        expect = sum(n for _d, n in library.days())
        check("History lists dictations through the real bridge", v and v["n"] > 0, str(v))
        check("stats came back from the app", v and v["stats"] == 3, str(v))
        check("the hotkey shows in the sidebar", v and "Option" in v["foot"], str(v))
        check("sample library has dictations", expect > 0)
        snap("1-history", next_)
    js("JSON.stringify({n: document.querySelectorAll('.entry').length, stats: document.querySelectorAll('.stat').length,"
       "foot: document.getElementById('side-foot').textContent})", got)


@step(0.1)
def layout_history(next_):
    js(LAYOUT, lambda v, e: (check("History fits the window", v and not v["sideways"] and not v["overflow"], str(v)), next_()))


@step(0.1)
def play(next_):
    js("document.querySelector('.entry [data-act=play]:not([disabled])').click(); 'ok'", lambda v, e: None)

    def later():
        playing = home._sound is not None and home._sound.isPlaying()
        check("Play starts the recording through macOS", playing)

        def state(v, e):
            check("the row shows it is playing", v == 1, str(v))
            js("document.querySelector('.entry.playing [data-act=play]').click(); 'ok'", lambda v2, e2: None)
            AppHelper.callLater(0.4, lambda: (check("Stop stops it", home._sound is None or not home._sound.isPlaying()), next_()))
        js("document.querySelectorAll('.entry.playing').length", state)
    AppHelper.callLater(0.5, later)


@step(0.1)
def copy(next_):
    def got(v, e):
        def later():
            text = pb.stringForType_("public.utf8-plain-text")
            check("Copy puts the dictation on the clipboard", text == v, f"{text!r} vs {v!r}")
            check("your clipboard is put back exactly", restore_clipboard())
            next_()
        AppHelper.callLater(0.5, later)
    js("(() => { const a = document.querySelector('.entry:not(.failed)'); a.querySelector('[data-act=copy]').click();"
       "return JSON.stringify(History.find(a.dataset.id).text); })()", got)


@step(0.1)
def retry(next_):
    js("(() => { const a = document.querySelector('.entry.failed'); window.__rid = a.dataset.id;"
       "a.querySelector('[data-act=retry]').click(); return 'ok'; })()", lambda v, e: None)

    def later():
        def got(v, e):
            check("Retry on a failed dictation fills it in", v and v["failed"] is False and v["toast"] == "Transcribed again", str(v))
            next_()
        js("JSON.stringify({failed: !!document.querySelector('.entry.failed[data-id=\"' + window.__rid + '\"]'),"
           "toast: document.getElementById('toast').innerText.trim()})", got)
    AppHelper.callLater(2.0, later)


@step(0.1)
def calendar(next_):
    js("document.getElementById('cal-btn').click(); 'ok'", lambda v, e: AppHelper.callLater(0.3, lambda: snap("2-calendar", next_)))


@step(0.1)
def search(next_):
    js("document.getElementById('cal-btn').click(); const q = document.getElementById('h-q'); q.value = 'deck';"
       "q.dispatchEvent(new Event('input')); 'ok'", lambda v, e: None)

    def later():
        def got(v, e):
            check("search shows highlighted matches", v and v["marks"] > 0 and v["rows"] > 0, str(v))
            snap("3-search", next_)
        js("JSON.stringify({marks: document.querySelectorAll('.entry mark').length, rows: document.querySelectorAll('.entry').length})", got)
    AppHelper.callLater(0.8, later)


@step(0.1)
def new_dictation_arrives(next_):
    js("History.reset(); 'ok'", lambda v, e: None)
    eid = library.new_id()
    library.add({"id": eid, "t": __import__("time").time(), "app": "Slack", "status": "ok",
                 "text": "This one arrived while the window was open.", "raw": "", "engine": "groq", "seconds": 2})

    def later():
        js("document.querySelector('.entry .text').textContent",
           lambda v, e: (check("a new dictation appears by itself", v == "This one arrived while the window was open.", str(v)), next_()))
    AppHelper.callLater(2.6, later)


@step(0.1)
def to_dictionary(next_):
    home.show("dictionary")                     # the menu's Dictionary item on an open window
    AppHelper.callLater(0.6, lambda: js("JSON.stringify({tab: tab, rows: document.querySelectorAll('.word').length})",
                                        lambda v, e: (check("the menu switches the open window to Dictionary", v and v["tab"] == "dictionary" and v["rows"] == 6, str(v)),
                                                      snap("4-dictionary", next_))))


@step(0.1)
def add_word(next_):
    js("Dict.add(); const m = document.querySelector('.modal'); const w = m.querySelector('#f-word'); w.value = 'Meenakshi Iyer';"
       "w.dispatchEvent(new Event('input')); const f = m.querySelector('#f-fix'); f.checked = true; f.dispatchEvent(new Event('change'));"
       "const x = m.querySelector('#f-wrong'); x.value = 'minakshi iyer'; x.dispatchEvent(new Event('input')); 'ok'", lambda v, e: None)

    def shot():
        snap("5-add-word", lambda: js("document.querySelector('.modal [data-yes]').click(); 'ok'", lambda v, e: AppHelper.callLater(0.6, saved_)))

    def saved_():
        got = [r for r in dictionary.entries() if r["word"] == "Meenakshi Iyer"]
        check("Add word saves through the real bridge", got and got[0].get("wrong") == "minakshi iyer", str(got))
        next_()
    AppHelper.callLater(0.4, shot)


@step(0.1)
def settings(next_):
    js("show('settings'); 'ok'", lambda v, e: None)

    def later():
        js("JSON.stringify({rows: document.querySelectorAll('.set').length})",
           lambda v, e: (check("Settings shows every row", v and v["rows"] == 12, str(v)), snap("6-settings", next_)))
    AppHelper.callLater(0.6, later)


@step(0.1)
def setting_change(next_):
    js("document.querySelector('[data-seg=language] [data-v=hinglish]').click(); 'ok'", lambda v, e: None)

    def later():
        import config
        check("a setting changed in the window is saved", config.get("language") == "hinglish")
        check("the app is told so it can update", ("changed", "language") in opened)
        js("document.querySelector('[data-open=setup_groq]').click(); 'ok'", lambda v, e: None)
        AppHelper.callLater(0.5, lambda: (check("Change key opens setup at the Groq step", "groq" in opened, str(opened)), next_()))
    AppHelper.callLater(0.6, later)


@step(0.1)
def smallest(next_):
    home._win.setContentSize_((720.0, 500.0))
    js("show('history'); 'ok'", lambda v, e: None)

    def later():
        js(LAYOUT, lambda v, e: (check("the smallest window still fits", v and not v["sideways"] and not v["overflow"], str(v)),
                                 snap("7-smallest", next_)))
    AppHelper.callLater(0.8, later)


@step(0.1)
def close(next_):
    home._win.close()
    AppHelper.callLater(0.3, lambda: (check("closing the window releases it", home._win is None and home._sound is None), next_()))


def finish():
    bad = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(bad)} of {len(results)} passed. Pictures in dist/ui/home-*.png", file=real_out, flush=True)
    os._exit(1 if bad else 0)


AppHelper.callLater(30, lambda: (print("FAIL timed out", file=real_out, flush=True), restore_clipboard(), os._exit(2)))
run()
AppHelper.runEventLoop()
