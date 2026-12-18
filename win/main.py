"""
Dictum for Windows.

  Hold left Alt           speak, release to type
  Double-tap left Alt     lock for hands-free dictation, tap once to finish
  Esc                     cancel

Threads:
  UI thread    the Win32 message loop: pill, tray, and the shared Controller.
               Everything that changes app state runs here.
  hooks        the global keyboard and mouse hooks (win/hooks.py); they only
               post events to the UI thread.
  workers      transcription and clean-up (started by the Controller).

`Dictum.exe --setup [step]` opens only the setup window, in its own process.
"""

import ctypes
import os
import queue
import subprocess
import sys
import threading
import time

import config

os.makedirs(config.CONFIG_DIR, exist_ok=True)
try:
    if os.path.exists(config.LOG_FILE) and os.path.getsize(config.LOG_FILE) > 1_000_000:
        os.replace(config.LOG_FILE, config.LOG_FILE + ".1")
except Exception:
    pass
_LOG = open(config.LOG_FILE, "a", buffering=1, encoding="utf-8")
sys.stdout = _LOG                       # a windowed app has no console: keep prints safe
sys.stderr = _LOG
import faulthandler                     # noqa: E402  a native crash still leaves a trace
faulthandler.enable(_LOG)


def log(msg):
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


import autostart
import setup_page
import updater
from audio import AudioCapture
from controller import Controller
from version import VERSION

from . import hooks, inject, w32
from .pill import Pill
from .tray import Tray

_MUTEX = "DictumRunning"                # the installer checks this name too
_SETUP_MUTEX = "DictumSetupWindow"
_HOME_MUTEX = "DictumHomeWindow"
_GLYPH = {"left_alt": "Alt", "right_alt": "Alt", "right_ctrl": "Ctrl"}
STEPS = setup_page.STEPS["win"]


def app_path():
    """The program to start again: Dictum.exe when installed, else this script."""
    return sys.executable if getattr(sys, "frozen", False) else os.path.abspath(sys.argv[0])


def relaunch_args(*extra):
    if getattr(sys, "frozen", False):
        return [sys.executable, *extra]
    return [sys.executable, "-m", "win.main", *extra]


def _mutex(name):
    """Returns the handle if this process is the first to hold `name`, else None."""
    h = w32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == w32.ERROR_ALREADY_EXISTS:
        w32.CloseHandle(h)
        return None
    return h


class App:
    def __init__(self):
        self._jobs = queue.Queue()
        self._wndproc = w32.WNDPROC(self._proc)
        self.hwnd = w32.make_window("DictumMain", self._wndproc, parent=w32.HWND_MESSAGE)
        inject.set_logger(log)
        self.pill = Pill(on_frame=lambda: self.ctl.frame())
        self.ctl = Controller(self.pill, AudioCapture(), inject, self.post, log, "Ctrl+V")
        self.hooks = hooks.Hooks(post=lambda kind: self.post(self._key_event, kind),
                                 key_name=lambda: config.get("hotkey"))
        self.tray = Tray(self.menu, VERSION)
        self._hotkey = config.get("hotkey")
        self._refresh()

    # -- running work on the UI thread -----------------------------------------------------

    def post(self, fn, *args):
        """Run fn(*args) on the UI thread. Safe from any thread."""
        self._jobs.put((fn, args))
        w32.PostMessageW(self.hwnd, w32.WM_APP, 0, 0)

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == w32.WM_APP:
            while True:
                try:
                    fn, args = self._jobs.get_nowait()
                except queue.Empty:
                    break
                try:
                    fn(*args)
                except Exception as e:
                    log(f"error: {e}")
            return 0
        return w32.DefWindowProcW(hwnd, msg, wparam, lparam)

    # -- input --------------------------------------------------------------------------------

    def _key_event(self, kind):
        if kind == "down":
            hk = config.get("hotkey")              # it may have been changed in the Home window
            if hk != self._hotkey:
                self._hotkey = hk
                self._refresh()
            self.ctl.hotkey(True)
        elif kind == "up":
            self.ctl.hotkey(False)
        elif kind == "escape":
            self.ctl.escape()
        elif kind == "mouse":
            self.ctl.mouse()
        else:
            self.ctl.other_key()

    # -- menu -----------------------------------------------------------------------------------

    def menu(self, name, value):
        """Called from the tray thread; state queries answer at once, actions go to the UI thread."""
        if name == "autostart_state":
            return autostart.enabled(app_path())
        self.post(self._menu, name, value)
        return None

    def _menu(self, name, value):
        if name == "paste_last":
            text = self.ctl.last_text()
            if text:                            # let the menu close so focus returns to the app
                threading.Timer(0.3, lambda: self.post(inject.insert, text)).start()
        elif name == "copy_last":
            self.ctl.copy_last()
        elif name == "retry_last":
            self.ctl.retry_last()
        elif name == "home":
            self.open_home(value or "history")
        elif name == "setup":
            self.open_setup(STEPS[value])
        elif name == "restart":
            log("restarting to apply update")
            subprocess.Popen(relaunch_args("--after-restart"), close_fds=True)
            self.quit()
        elif name == "quit":
            self.quit()
        self._refresh()

    def _refresh(self):
        self.pill.set_key_glyph(_GLYPH.get(config.get("hotkey"), "Alt"))
        self.tray.refresh()

    def open_setup(self, step=0):
        subprocess.Popen(relaunch_args("--setup", str(step)), close_fds=True)

    def open_home(self, tab="history"):
        subprocess.Popen(relaunch_args("--home", tab), close_fds=True)

    def _first_open_step(self):
        if not config.get("mic_ok"):
            return STEPS["mic"]
        if not config.get_key("groq"):
            return STEPS["groq"]
        return STEPS["deepgram"] if not config.get_key("deepgram") else STEPS["try"]

    # -- life cycle -------------------------------------------------------------------------------

    def run(self):
        if not self.hooks.start():
            log("could not install the keyboard hook")
        from . import uia
        uia.warm()
        self.tray.start()
        if not (config.get("onboarded") and config.keys_configured()):
            self.open_setup(self._first_open_step())
        elif config.get("autostart") is None:
            config.put("autostart", autostart.set_enabled(app_path(), True))
        updater.confirm_started()
        updater.watch(lambda v: self.post(self.tray.update_ready, v), log)
        threading.Thread(target=_housekeeping, daemon=True).start()
        log(f"ready (Dictum {VERSION} for Windows)")
        w32.message_loop()

    def quit(self):
        self.ctl.abort()
        self.hooks.stop()
        self.tray.stop()
        w32.PostQuitMessage(0)


def _housekeeping():
    """Bring old history and dictionary files in, then trim old recordings now and every six hours."""
    import dictionary
    import library
    while True:
        try:
            library.migrate()
            dictionary.entries()
            n = library.purge()
            if n:
                log(f"history: removed {n} old recordings")
        except Exception as e:
            log(f"housekeeping error: {e}")
        time.sleep(6 * 3600)


def run_home(tab, retried=False):
    from .home_win import HomeWindow, ask_open
    handle = _mutex(_HOME_MUTEX)
    if handle is None:
        ask_open(tab)                                  # the open window comes forward on this tab
        return
    log(f"home window: opening {tab}")
    if os.environ.get("DICTUM_HOME_TEST"):             # tests only: where is a stuck window stuck?
        faulthandler.dump_traceback_later(60, exit=False, file=_LOG)
    window = HomeWindow(tab, log)
    window.run()
    if window.failed and not retried:
        w32.CloseHandle(handle)
        subprocess.Popen(relaunch_args("--home", tab, "--retried"), close_fds=True)


def run_setup(step, retried=False):
    from .setup_win import SetupWindow
    handle = _mutex(_SETUP_MUTEX)
    if handle is None:
        log("setup window already open")
        return
    log(f"setup window: opening step {step + 1}")
    if os.environ.get("DICTUM_HANG_PROBE"):           # tests only: where is a stuck window stuck?
        faulthandler.dump_traceback_later(25, exit=False, file=_LOG)
    window = SetupWindow(step, log)
    window.run()
    if window.failed and not retried:
        # A fresh process gets a fresh WebView2 start; release the lock so it can open.
        w32.CloseHandle(handle)
        subprocess.Popen(relaunch_args("--setup", str(step), "--retried"), close_fds=True)
        return
    if config.keys_configured() and config.get("autostart") is None:
        config.put("autostart", autostart.set_enabled(app_path(), True))


def self_test():
    """Used by the build: prove the installed app carries everything it needs."""
    import numpy
    import pystray
    import sounddevice
    import webview
    import win.home_win
    import win.setup_win
    import win.uia
    import clr                                    # .NET bridge for the setup window
    from webview.platforms import winforms        # loads WinForms and the WebView2 libraries
    _ = (clr, winforms)
    base = os.path.dirname(os.path.abspath(sys.executable))
    # Modules frozen inside Dictum.exe itself (PyInstaller's start-up code) carry a
    # relative name, not a path on disk; only real files from elsewhere count.
    # Windows' own .NET system libraries are meant to come from Windows.
    system = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))
    stray = sorted({m.__file__ for m in list(sys.modules.values())
                    if getattr(m, "__file__", None) and os.path.isabs(m.__file__)
                    and not os.path.normcase(m.__file__).startswith(os.path.normcase(base))
                    and not os.path.normcase(m.__file__).startswith(system)
                    and ".zip" not in m.__file__ and "updates" not in m.__file__})
    report = (f"Dictum {VERSION} self-test: numpy {numpy.__version__}, sounddevice {sounddevice.__version__}, "
              f"pystray ok, pywebview {getattr(webview, '__version__', 'ok')}, "
              f"modules outside the app: {stray or 'none'}\n")
    out = os.environ.get("DICTUM_SELFTEST_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(report)
    _ = (pystray, win.home_win, win.setup_win, win.uia)
    return 1 if stray else 0


def main(argv):
    if os.environ.get("DICTUM_SELFTEST"):
        return self_test()
    if "--home" in argv:
        i = argv.index("--home")
        tab = argv[i + 1] if len(argv) > i + 1 and argv[i + 1] in ("history", "dictionary", "settings") else "history"
        run_home(tab, retried="--retried" in argv)
        return 0
    if "--setup" in argv:
        # The setup window's host (WinForms) manages screen scaling itself: setting it
        # here as well can make Windows rebuild the window while WebView2 is starting.
        i = argv.index("--setup")
        step = int(argv[i + 1]) if len(argv) > i + 1 and argv[i + 1].isdigit() else 0
        run_setup(step, retried="--retried" in argv)
        return 0
    if w32.SetProcessDpiAwarenessContext is not None:
        w32.SetProcessDpiAwarenessContext(w32.DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
    handle = None
    for _ in range(50 if "--after-restart" in argv else 1):
        handle = _mutex(_MUTEX)
        if handle is not None:
            break
        time.sleep(0.2)                         # the old copy is still closing
    if handle is None:
        # Already running (perhaps hidden in the tray overflow): open the Home window,
        # or setup if it is not finished, so opening Dictum from the Start menu always
        # does something visible.
        if config.get("onboarded") and config.keys_configured():
            log("already running; opening the Home window")
            subprocess.Popen(relaunch_args("--home", "history"), close_fds=True)
        else:
            log("already running; opening the setup window")
            subprocess.Popen(relaunch_args("--setup", "0"), close_fds=True)
        return 0
    App().run()
    return 0


def _run(argv):
    """A windowless program has nowhere to print a crash: put it in the log instead."""
    try:
        return main(argv)
    except SystemExit:
        raise
    except BaseException:
        import traceback
        log("crashed: " + traceback.format_exc().replace("\n", " | "))
        return 1


if __name__ == "__main__":
    sys.exit(_run(sys.argv[1:]))
