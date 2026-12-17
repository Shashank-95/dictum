"""
Dictum - voice dictation for macOS.

  Hold the hotkey          speak, release to type
  Double-tap the hotkey    lock for hands-free dictation, tap once to finish
  Esc                      cancel

Speech goes to Groq Whisper and Deepgram at once, is cleaned up by an LLM
(fillers, stutters, self-corrections, your vocabulary) and typed into the
focused app. Every dictation is kept in History so nothing is ever lost.
"""

import fcntl
import os
import subprocess
import sys
import time

import numpy as np

import config

os.makedirs(config.CONFIG_DIR, exist_ok=True)
try:
    if os.path.exists(config.LOG_FILE) and os.path.getsize(config.LOG_FILE) > 1_000_000:
        os.replace(config.LOG_FILE, config.LOG_FILE + ".1")
except Exception:
    pass
_LOG = open(config.LOG_FILE, "a", buffering=1)
sys.stdout = _LOG
sys.stderr = _LOG


def log(msg):
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


import rumps
from AppKit import NSBundle, NSEvent
from Foundation import NSDictionary
from PyObjCTools import AppHelper

import autostart
import hotkey
import inject
import setup_page
import updater
from audio import AudioCapture
from controller import Controller
from indicator import RecordingIndicator
from onboarding import Onboarding
from version import VERSION

_MASK_FLAGS      = 1 << 12
_MASK_KEYDOWN    = 1 << 10
_MASK_MOUSEDOWN  = (1 << 1) | (1 << 3)
_KEY_ESC         = 53
_GLYPH = {"left_option": "⌥", "right_option": "⌥", "right_command": "⌘",
          "left_control": "⌃", "fn": "fn"}
_LANGS = {"en": "English", "hinglish": "Hindi + English"}
STEPS = setup_page.STEPS["mac"]

def _accessibility_trusted(prompt):
    try:
        from HIServices import AXIsProcessTrustedWithOptions
        opts = NSDictionary.dictionaryWithObject_forKey_(bool(prompt), "AXTrustedCheckOptionPrompt")
        return bool(AXIsProcessTrustedWithOptions(opts))
    except Exception as e:
        log(f"accessibility check error: {e}")
        return False


class DictumApp(rumps.App):

    def __init__(self):
        super().__init__("Dictum", quit_button="Quit Dictum")
        icon = os.path.join(NSBundle.mainBundle().resourcePath() or "", "menubar.png")
        if os.path.exists(icon):
            self.icon, self.template, self.title = icon, True, None
        else:
            self.title = "D"                # running from source, outside the app bundle
        self._pill = None
        self._setup = None
        self._monitors = []
        self.ctl = None            # the shared dictation controller, made once the pill exists
        inject.set_logger(log)
        config.ensure_dictionary()
        config.secure()
        self._build_menu()
        self._boot = rumps.Timer(self._start, 0.2)
        self._boot.start()

    # -- menu ------------------------------------------------------------------

    def _build_menu(self):
        self._hint = rumps.MenuItem("")
        self._update_item = rumps.MenuItem(f"Dictum {VERSION}", callback=None)
        self._hk_menu = rumps.MenuItem("Hotkey")
        for name, (label, _code, _flag) in hotkey.KEYS.items():
            item = rumps.MenuItem(label, callback=self._pick_hotkey)
            item._vt = name
            self._hk_menu.add(item)
        self._lang_menu = rumps.MenuItem("Language")
        for name, label in _LANGS.items():
            item = rumps.MenuItem(label, callback=self._pick_language)
            item._vt = name
            self._lang_menu.add(item)
        self._cleanup_item = rumps.MenuItem("Smart clean-up", callback=self._toggle_cleanup)
        self._clip_item = rumps.MenuItem("Keep my clipboard", callback=self._toggle_clipboard)
        self._login_item = rumps.MenuItem("Open at login", callback=self._toggle_login)
        self.menu = [
            self._hint, None,
            rumps.MenuItem("Paste last dictation", callback=self._paste_last),
            rumps.MenuItem("Copy last dictation", callback=self._copy_last),
            rumps.MenuItem("Retry last recording", callback=self._retry_last),
            rumps.MenuItem("Open history", callback=lambda _: self._open(config.HISTORY_FILE)),
            None,
            self._hk_menu, self._lang_menu, self._cleanup_item, self._clip_item, self._login_item,
            rumps.MenuItem("Edit dictionary...", callback=lambda _: self._open(config.ensure_dictionary())),
            None,
            rumps.MenuItem("Set up Dictum...", callback=lambda _: self._setup.show(0)),
            rumps.MenuItem("API keys...", callback=lambda _: self._setup.show(STEPS["groq"])),
            rumps.MenuItem("Open log", callback=lambda _: self._open(config.LOG_FILE)),
            self._update_item,
            None,
        ]
        self._refresh_menu()

    def _refresh_menu(self):
        hk = config.get("hotkey")
        if hk not in hotkey.KEYS:
            hk = "left_option"
        label = hotkey.KEYS[hk][0]
        self._hint.title = f"Hold {label} to dictate - double-tap to lock"
        for item in self._hk_menu.values():
            item.state = 1 if getattr(item, "_vt", None) == hk else 0
        for item in self._lang_menu.values():
            item.state = 1 if getattr(item, "_vt", None) == config.get("language") else 0
        self._cleanup_item.state = 1 if config.get("cleanup") else 0
        self._clip_item.state = 1 if config.get("restore_clipboard") else 0
        self._login_item.state = 1 if autostart.enabled(_bundle()) else 0
        if config.get("onboarded") and config.get("autostart") is None and _bundle().endswith(".app"):
            config.put("autostart", autostart.set_enabled(_bundle(), True))     # on by default after setup
            self._login_item.state = 1 if autostart.enabled(_bundle()) else 0
        if self._pill is not None:
            self._pill.set_key_glyph(_GLYPH.get(hk, "key"))

    def _pick_hotkey(self, sender):
        config.put("hotkey", sender._vt)
        self.ctl.abort()
        self._refresh_menu()

    def _pick_language(self, sender):
        config.put("language", sender._vt)
        self._refresh_menu()

    def _toggle_cleanup(self, _):
        config.put("cleanup", not config.get("cleanup"))
        self._refresh_menu()

    def _toggle_clipboard(self, _):
        config.put("restore_clipboard", not config.get("restore_clipboard"))
        self._refresh_menu()

    def _toggle_login(self, _):
        if not _bundle().endswith(".app"):
            return                          # running from source: nothing to open at login
        config.put("autostart", autostart.set_enabled(_bundle(), not autostart.enabled(_bundle())))
        self._refresh_menu()

    def _open(self, path):
        if not os.path.exists(path):
            open(path, "a").close()
        subprocess.Popen(["open", "-t", path])

    def _copy_last(self, _):
        self.ctl.copy_last()

    def _paste_last(self, _):
        text = self.ctl.last_text()
        if text:
            # give the menu a moment to close so focus returns to the target app
            rumps.Timer(lambda t: (t.stop(), inject.insert(text)), 0.35).start()

    def _retry_last(self, _):
        self.ctl.retry_last()

    # -- updates ---------------------------------------------------------------------

    def _update_ready(self, version):
        self._update_item.title = f"Restart to update to {version}"
        self._update_item.set_callback(self._restart)

    def _restart(self, _):
        bundle = NSBundle.mainBundle().bundlePath()
        log("restarting to apply update")
        subprocess.Popen(["/bin/sh", "-c", 'sleep 1; open "$0"', bundle])
        rumps.quit_application()

    # -- start-up ----------------------------------------------------------------

    def _start(self, timer):
        timer.stop()
        self._pill = RecordingIndicator(on_frame=lambda: self.ctl.frame())
        self.ctl = Controller(self._pill, AudioCapture(), inject, AppHelper.callAfter, log, "\u2318V")
        self._setup = Onboarding(on_change=self._refresh_menu, log=log)
        self._refresh_menu()
        self._install_local_monitors()
        if _accessibility_trusted(prompt=False):
            self._install_monitors()
        else:
            # The hotkey cannot be seen until Accessibility is granted. Keep
            # checking so it starts working the moment the switch is flipped.
            log("waiting for accessibility permission")
            self._boot = rumps.Timer(self._await_trust, 1.5)
            self._boot.start()
        if not (config.get("onboarded") and config.keys_configured() and inject.trusted()):
            self._setup.show(self._first_open_step())
        updater.confirm_started()
        updater.watch(lambda v: AppHelper.callAfter(self._update_ready, v), log)
        log(f"ready (Dictum {VERSION})")

    def _first_open_step(self):
        """Open the setup window at the first thing still missing."""
        if not config.get("mic_ok"):
            return STEPS["mic"]
        if not inject.trusted():
            return STEPS["ax"]
        if not config.get_key("groq"):
            return STEPS["groq"]
        return STEPS["deepgram"] if not config.get_key("deepgram") else STEPS["try"]

    def _await_trust(self, timer):
        if _accessibility_trusted(prompt=False):
            timer.stop()
            self._install_monitors()
            log("accessibility granted")

    def _install_monitors(self):
        add = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_
        self._monitors = [
            add(_MASK_FLAGS, self._on_flags),
            add(_MASK_KEYDOWN, self._on_key),
            add(_MASK_MOUSEDOWN, self._on_mouse),
        ]

    def _install_local_monitors(self):
        """Global monitors skip our own windows, so the setup window needs these."""
        def passing(handler):
            def run(event):
                handler(event)
                return event
            return run
        add = NSEvent.addLocalMonitorForEventsMatchingMask_handler_
        self._local = [add(_MASK_FLAGS, passing(self._on_flags)),
                       add(_MASK_KEYDOWN, passing(self._on_key))]

    # -- events (all on the main thread) -----------------------------------------

    def _on_flags(self, event):
        try:
            hk = config.get("hotkey")
            _label, code, flag = hotkey.KEYS.get(hk, hotkey.KEYS["left_option"])
            if event.keyCode() == code:
                self.ctl.hotkey(bool(event.modifierFlags() & flag))
        except Exception as e:
            log(f"hotkey error: {e}")

    def _on_key(self, event):
        try:
            if event.keyCode() == _KEY_ESC:
                self.ctl.escape()
            else:
                self.ctl.other_key()
        except Exception as e:
            log(f"key error: {e}")

    def _on_mouse(self, _event):
        self.ctl.mouse()


def _bundle():
    return str(NSBundle.mainBundle().bundlePath())


def _single_instance():
    """Two copies would both type every dictation. Returns the held lock, or None."""
    lock = open(os.path.join(config.CONFIG_DIR, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return lock
    except OSError:
        return None


def _self_test():
    """Used by the build: prove the bundle carries everything it needs."""
    inside = os.path.dirname(os.path.dirname(os.path.abspath(sys.executable)))
    stray = sorted({m.__file__ for m in list(sys.modules.values())
                    if getattr(m, "__file__", None) and not m.__file__.startswith(inside)
                    and ".zip" not in m.__file__})
    sys.__stdout__.write(f"Dictum {VERSION} self-test: numpy {np.__version__}, "
                         f"modules outside the bundle: {stray or 'none'}\n")
    return 1 if stray else 0


if __name__ == "__main__":
    if os.environ.get("DICTUM_SELFTEST"):
        sys.exit(_self_test())
    _instance = _single_instance()
    if _instance is None:
        log("already running, exiting")
        sys.exit(0)
    config.migrate()
    DictumApp().run()
