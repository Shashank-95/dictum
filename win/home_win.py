"""
The Dictum Home window on Windows: History, Dictionary and Settings.

Like the setup window it runs as its own process (Dictum.exe --home [tab]),
so WebView2 never shares a thread with the hotkey, the pill or the tray. It
reads and writes the same files as the running app: the library takes a lock
for every change, the dictionary and settings are replaced atomically, and
the app reads both afresh on every dictation.

Opening Dictum again while the window is open brings it forward, on the tab
asked for: the new process leaves a note (home.request) that this window
picks up within a second, then exits.

The page is home_page.py and the behaviour is home_logic.py, both shared with
the Mac.
"""

import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time

import autostart
import config
import home_page
from home_logic import HomeLogic
from version import SITE

from . import hooks, inject

TITLE = "Dictum"

# Windows' own sound player (winmm), called directly: the same thing the winsound
# module wraps, without needing that module inside the installed program.
_SND_ASYNC, _SND_NODEFAULT, _SND_FILENAME = 0x0001, 0x0002, 0x00020000
try:
    import ctypes
    _PlaySoundW = ctypes.WinDLL("winmm").PlaySoundW
    _PlaySoundW.argtypes = (ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint)
    _PlaySoundW.restype = ctypes.c_int
except (OSError, AttributeError):
    _PlaySoundW = None


def _stop_sound():
    if _PlaySoundW is not None:
        _PlaySoundW(None, None, 0)
REQUEST = os.path.join(config.CONFIG_DIR, "home.request")
_SHORT = {"left_alt": "Left Alt", "right_alt": "Right Alt", "right_ctrl": "Right Ctrl"}


def ask_open(tab):
    """
    Called by a second --home process: the open window switches to `tab`, and
    this process (the one the person just launched, which Windows lets take
    focus) brings that window forward with Windows' own calls. The open window
    never moves itself from a background thread: in pywebview that can deadlock
    with a page script call.
    """
    try:
        with open(REQUEST, "w", encoding="utf-8") as f:
            json.dump({"tab": tab, "t": time.time()}, f)
    except OSError:
        pass
    try:
        _bring_forward()
    except Exception:
        pass


def _bring_forward():
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(hwnd, title, 64)
        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls, 128)
        if title.value == TITLE and cls.value.startswith("WindowsForms"):
            found.append(hwnd)
            return False
        return True
    user32.EnumWindows(proc(each), 0)
    if not found:
        return
    hwnd = found[0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                     # SW_RESTORE
    user32.SetForegroundWindow(hwnd)


def _app_path():
    return sys.executable if getattr(sys, "frozen", False) else os.path.abspath(sys.argv[0])


def _relaunch(*extra):
    if getattr(sys, "frozen", False):
        return [sys.executable, *extra]
    return [sys.executable, "-m", "win.main", *extra]


class _Api:
    """What the page can call: window.pywebview.api.message(json)."""

    def __init__(self, owner):
        self._owner = owner

    def message(self, payload):
        try:
            self._owner.on_message(json.loads(payload))
        except Exception as e:
            print(f"home message error: {e}", flush=True)


class _InitWatch(logging.Handler):
    def __init__(self, on_fail):
        super().__init__()
        self._on_fail = on_fail

    def emit(self, record):
        if "initialization failed" in record.getMessage():
            self._on_fail()


class HomeWindow(HomeLogic):
    LOAD_TIMEOUT = 12.0

    def __init__(self, tab="history", log=print):
        super().__init__(log, guide_url=SITE + "/guide?os=win")
        self._tab = tab
        self._window = None
        self._ready = False
        self.failed = False
        self._out = queue.Queue()
        # pywebview's evaluate_js and window calls (show, on_top) each wait on the
        # window's thread; two at once from different threads can deadlock, so every
        # one of them takes this lock.
        self._js_lock = threading.Lock()

    def run(self):
        import webview
        try:
            sw, sh = int(webview.screens[0].width), int(webview.screens[0].height)
        except Exception:
            sw, sh = 1280, 800
        w, h = min(1000, sw - 80), min(700, sh - 90)
        self._window = webview.create_window(
            TITLE, html=home_page.build("win", self._tab), js_api=_Api(self),
            width=w, height=h, min_size=(720, 500), resizable=True, background_color="#F6F4EF")
        self._window.events.loaded += self._loaded
        self._window.events.closing += self._closing
        logging.getLogger("pywebview").addHandler(_InitWatch(self._give_up))
        self._started = time.time()
        threading.Thread(target=self._loop, name="home-tick", daemon=True).start()
        webview.start(gui="edgechromium", private_mode=True)
        self.stop()

    def _loaded(self):
        self._ready = True
        try:
            os.remove(REQUEST)
        except OSError:
            pass
        if os.environ.get("DICTUM_HOME_TEST"):         # tests only: drive the real page, then close
            threading.Thread(target=self._self_test, args=(os.environ["DICTUM_HOME_TEST"],), daemon=True).start()

    def _self_test(self, out_path):
        import dictionary
        from .setup_win import read_clipboard
        results = []

        def check(name, ok, detail=""):
            results.append([name, bool(ok), str(detail)[:200]])
            self._log(f"home self-check: {'ok' if ok else 'FAILED'} {name}")

        def ev(code):
            with self._js_lock:
                try:
                    return self._window.evaluate_js(code)
                except Exception as e:
                    return f"error: {e}"

        def wait_for(code, seconds=10):
            end = time.time() + seconds
            while time.time() < end:
                v = ev(code)
                if v and not (isinstance(v, str) and v.startswith("error")):
                    return v
                time.sleep(0.25)
            return ev(code)

        time.sleep(1.5)
        n = wait_for("document.querySelectorAll('.entry').length")
        check("History lists dictations through WebView2", isinstance(n, int) and n > 0, n)
        played = []
        real_play = self._play
        self._play = lambda path: played.append(real_play(path)) or played[-1]
        ev("document.querySelector('.entry [data-act=play]:not([disabled])').click()")
        time.sleep(0.8)
        check("Play hands the recording to Windows' sound player", played == [True], played)
        ev("document.querySelector('.entry.playing [data-act=play]') && document.querySelector('.entry.playing [data-act=play]').click()")
        text = ev("(() => { const a = document.querySelector('.entry:not(.failed)'); a.querySelector('[data-act=copy]').click();"
                  " return History.find(a.dataset.id).text; })()")
        time.sleep(0.8)
        check("Copy puts the dictation on the clipboard", read_clipboard()[1] == text, f"{read_clipboard()[1]!r} vs {text!r}")
        ev("show('dictionary')")
        rows = wait_for("document.querySelectorAll('.word').length")
        check("Dictionary lists its words", isinstance(rows, int) and rows > 0, rows)
        ev("Dict.add(); setTimeout(() => { const m = document.querySelector('.modal'); const w = m.querySelector('#f-word');"
           " w.value = 'Meenakshi Iyer'; w.dispatchEvent(new Event('input')); const f = m.querySelector('#f-fix'); f.checked = true;"
           " f.dispatchEvent(new Event('change')); const x = m.querySelector('#f-wrong'); x.value = 'minakshi iyer';"
           " x.dispatchEvent(new Event('input')); m.querySelector('[data-yes]').click(); }, 200)")
        time.sleep(1.5)
        got = [r for r in dictionary.entries() if r["word"] == "Meenakshi Iyer"]
        check("Add word saves a correction", bool(got) and got[0].get("wrong") == "minakshi iyer", got)
        ev("show('settings')")
        time.sleep(0.8)
        ev("document.querySelector('[data-seg=language] [data-v=hinglish]').click()")
        time.sleep(1.0)
        check("a setting changed in the window is saved", config.get("language") == "hinglish", config.get("language"))
        ask_open("history")
        tab = None
        for _ in range(20):
            time.sleep(0.25)
            tab = ev("tab")
            if tab == "history":
                break
        check("opening Dictum again switches the open window", tab == "history", tab)
        wide = ev("document.documentElement.scrollWidth > innerWidth + 1")
        check("nothing spills sideways", wide is False, wide)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f)
        self._log("home window: self-check done")
        with self._js_lock:
            self._window.destroy()

    def _closing(self):
        self._ready = False
        try:
            self._stop()
        except Exception:
            pass

    def _give_up(self):
        if self._ready or self.failed:
            return
        self.failed = True
        self._log("home window: web view did not start; reopening")
        if self._window is not None:
            self._window.destroy()

    def _loop(self):
        """Once a second: tell the page about changes on disk, and answer a request to come forward."""
        while self._alive:
            time.sleep(1.0)
            if not self._ready:
                if not self.failed and time.time() - self._started > self.LOAD_TIMEOUT:
                    self._give_up()
                continue
            self.tick()
            try:
                with open(REQUEST, "r", encoding="utf-8") as f:
                    req = json.load(f)
                os.remove(REQUEST)
            except (OSError, ValueError):
                continue
            self.event("tab", {"tab": req.get("tab") or "history"})   # the new launch brings us forward

    # -- what HomeLogic needs ----------------------------------------------------------------

    def _js(self, code):
        if self._window is not None and self._ready:
            with self._js_lock:
                try:
                    self._window.evaluate_js(code)
                except Exception:
                    pass

    def _play(self, path):
        try:
            _stop_sound()
            return bool(_PlaySoundW(path, None, _SND_FILENAME | _SND_ASYNC | _SND_NODEFAULT))
        except Exception:
            return False

    def _stop(self):
        try:
            _stop_sound()
        except Exception:
            pass

    def _copy(self, text):
        return inject.copy_text(text)

    def _open_url(self, url):
        os.startfile(url)

    def _open_file(self, path):
        if not os.path.exists(path):
            open(path, "a").close()
        subprocess.Popen(["notepad.exe", path], close_fds=True)

    def _open_setup(self, step):
        from setup_page import STEPS
        steps = STEPS["win"]
        subprocess.Popen(_relaunch("--setup", str(steps.get(step, 0) if step else 0)), close_fds=True)

    def _pick_csv(self):
        import webview
        with self._js_lock:
            out = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False,
                                                  file_types=("Dictionary files (*.csv)",))
        if not out:
            return None
        return out[0] if isinstance(out, (list, tuple)) else out

    def _autostart(self):
        return autostart.enabled(_app_path())

    def _set_autostart(self, on):
        autostart.set_enabled(_app_path(), on)

    def _hotkeys(self):
        return [(k, v[0]) for k, v in hooks.KEYS.items()]

    def _hotkey_short(self):
        return _SHORT.get(config.get("hotkey"), "Left Alt")

    def _settings_changed(self, name):
        if name == "hotkey":
            self.event("info", self.info())     # the app reads the hotkey from settings on every key
