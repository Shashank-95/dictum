"""
The setup window on Windows: four steps (Microphone, Groq, Deepgram, Try it).

It runs as its own process (Dictum.exe --setup), so the window's web engine
(WebView2, through pywebview) never shares a thread with the hotkey, the pill
or the tray. Keys it saves go to Windows Credential Manager, which the running
app reads on every dictation, so they take effect at once.

The page is setup_page.py and the behaviour is setup_logic.py, both shared
with the Mac.
"""

import ctypes
import logging
import os
import queue
import threading
import time

import config
import setup_page
from setup_logic import SetupLogic
from version import SITE

from . import inject, w32

STEPS = setup_page.STEPS["win"]
TITLE = "Set up Dictum"

_LINKS = {
    "groq": "https://console.groq.com/keys",
    "deepgram": "https://console.deepgram.com/signup",
    "guide": SITE + "/guide?os=win#keys",
    "mic_settings": "ms-settings:privacy-microphone",
}


def read_clipboard():
    """(change counter, text or None)."""
    seq = w32.GetClipboardSequenceNumber()
    if not w32.IsClipboardFormatAvailable(w32.CF_UNICODETEXT):
        return seq, None
    if not inject._open_clipboard():
        return seq, None
    try:
        h = w32.GetClipboardData(w32.CF_UNICODETEXT)
        if not h:
            return seq, None
        size = w32.GlobalSize(h)
        if size > 64 * 1024:                     # far too long to be a key: do not read it
            return seq, None
        p = w32.GlobalLock(h)
        if not p:
            return seq, None
        try:
            return seq, ctypes.wstring_at(p, size // 2).split("\0", 1)[0]
        finally:
            w32.GlobalUnlock(h)
    finally:
        w32.CloseClipboard()


class _Api:
    """What the page can call: window.pywebview.api.message(json)."""

    def __init__(self, owner):
        self._owner = owner

    def message(self, payload):
        import json
        try:
            data = json.loads(payload)
            self._owner._call_main(self._owner._on_message, str(data.get("action")), data)
        except Exception as e:
            print(f"setup message error: {e}", flush=True)


class _InitWatch(logging.Handler):
    """pywebview reports a failed WebView2 start only in its log; listen for it."""

    def __init__(self, on_fail):
        super().__init__()
        self._on_fail = on_fail

    def emit(self, record):
        if "initialization failed" in record.getMessage():
            self._on_fail()


class SetupWindow(SetupLogic):
    LOAD_TIMEOUT = 12.0                       # a cold first start of WebView2 can take several seconds

    def __init__(self, step=0, log=print):
        super().__init__(STEPS, _LINKS, log=log)
        self._jobs = queue.Queue()
        self._window = None
        self._ready = False                  # the page has loaded and the window is open
        self._step = step
        self.failed = False                  # WebView2 did not start: the caller opens a fresh window

    def run(self):
        """Show the window; returns when it is closed."""
        import webview
        try:                                  # fit short laptop screens; the page has a compact layout
            height = max(560, min(800, int(webview.screens[0].height) - 90))
        except Exception:
            height = 700
        self._window = webview.create_window(
            TITLE, html=setup_page.build("win"), js_api=_Api(self),
            width=656, height=height, resizable=False, background_color="#F6F4EF")
        self._window.events.loaded += lambda: self._call_main(self._loaded)
        self._window.events.closing += self._closing
        logging.getLogger("pywebview").addHandler(_InitWatch(lambda: self._call_main(self._give_up)))
        self._started = time.time()
        threading.Thread(target=self._loop, name="setup", daemon=True).start()
        webview.start(gui="edgechromium", private_mode=True)
        self._jobs.put(None)
        if config.keys_configured():
            config.put("onboarded", True)

    def _closing(self):
        self._ready = False

    def _give_up(self):
        """WebView2 failed to start (it can, on the very first start): close and let the caller retry."""
        if self._ready or self.failed:
            return
        self.failed = True
        self._log("setup window: web view did not start; reopening")
        if self._window is not None:
            self._window.destroy()

    def _loaded(self):
        self._ready = True
        self._js(f"dictum.go({int(self._step)})")
        self._ignore_current_clipboard()
        self._push()

    def _loop(self):
        """The window's logic thread: page messages, key checks, and a tick each second."""
        while True:
            try:
                job = self._jobs.get(timeout=1.0)
            except queue.Empty:
                job = (self._tick, ())
            if job is None:
                return
            fn, args = job
            try:
                fn(*args)
            except Exception as e:
                self._log(f"setup error: {e}")

    def _tick(self):
        if not self._ready:
            if time.time() - self._started > self.LOAD_TIMEOUT:
                self._give_up()
            return
        self._push()
        self._watch_clipboard()

    # -- what SetupLogic needs from the platform -------------------------------------

    def _js(self, code):
        if self._window is not None and self._ready:
            try:
                self._window.evaluate_js(code)
            except Exception:
                pass                           # the page is not ready yet or is closing

    def _call_main(self, fn, *args):
        self._jobs.put((fn, args))

    def _clipboard(self):
        return read_clipboard()

    def _open(self, url):
        os.startfile(url)

    def _close(self):
        if self._window is not None:
            self._window.destroy()

    def _focus(self):
        pass                                   # WebView2 keeps keyboard focus in the page
