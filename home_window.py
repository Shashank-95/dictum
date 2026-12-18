"""
The Dictum Home window on macOS: History, Dictionary and Settings.

The page is home_page.py and the behaviour is home_logic.py, both shared with
Windows; this module is the window: a WKWebView, the bridge to it, and the
Mac pieces the logic asks for (playing a recording, the clipboard, the file
picker). All AppKit calls run on the main thread.
"""

import subprocess

import objc
from AppKit import (
    NSApp, NSBackingStoreBuffered, NSColor, NSOpenPanel, NSScreen, NSSound, NSWindow,
)
from Foundation import NSMakeRect, NSMakeSize, NSObject
from PyObjCTools import AppHelper
from WebKit import WKUserContentController, WKWebView, WKWebViewConfiguration

import autostart
import config
import hotkey
import home_page
import inject
from home_logic import HomeLogic
from onboarding import _ensure_edit_menu

_W, _H = 1000.0, 700.0
_STYLE = 1 | 2 | 4 | 8                     # titled, closable, miniaturizable, resizable
_GLYPH = {"left_option": "⌥ Option", "right_option": "Right ⌥", "right_command": "Right ⌘",
          "left_control": "⌃ Control", "fn": "fn"}


class _HomeBridge(NSObject):
    def initWithOwner_(self, owner):
        self = objc.super(_HomeBridge, self).init()
        if self is None:
            return None
        self._owner = owner
        return self

    def userContentController_didReceiveScriptMessage_(self, _controller, message):
        try:
            self._owner.on_message(dict(message.body()))
        except Exception as e:
            print(f"[Dictum] home message error: {e}", flush=True)

    def windowWillClose_(self, _note):
        self._owner._closed()


def _main(fn, *args):
    """Run fn on the main thread and wait for its result."""
    import threading
    if threading.current_thread() is threading.main_thread():
        return fn(*args)
    box, done = [], threading.Event()

    def run():
        try:
            box.append(fn(*args))
        except Exception as e:
            box.append(e)
        done.set()
    AppHelper.callAfter(run)
    done.wait(600)
    out = box[0] if box else None
    if isinstance(out, Exception):
        raise out
    return out


class HomeWindow(HomeLogic):
    """One per app. show(tab) opens or brings it forward."""

    def __init__(self, bundle_path, open_setup, on_change, log=print):
        super().__init__(log)
        self._bundle = bundle_path
        self._setup = open_setup
        self._on_change = on_change
        self._win = None
        self._web = None
        self._sound = None
        self._bridge = _HomeBridge.alloc().initWithOwner_(self)
        self._timer = None

    @property
    def visible(self):
        return self._win is not None

    def show(self, tab=None):
        if self._win is None:
            self._build(tab or "history")
        elif tab:
            self.event("tab", {"tab": tab})
        NSApp.activateIgnoringOtherApps_(True)
        self._win.makeKeyAndOrderFront_(None)

    def notify(self):
        """A dictation finished: let an open window show it straight away."""
        if self._win is not None:
            self.tick()

    def _build(self, tab):
        _ensure_edit_menu()
        screen = NSScreen.mainScreen().visibleFrame()
        w = min(_W, screen.size.width - 60)
        h = min(_H, screen.size.height - 60)
        x = screen.origin.x + (screen.size.width - w) / 2.0
        y = screen.origin.y + (screen.size.height - h) / 2.0
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, w, h), _STYLE, NSBackingStoreBuffered, False)
        win.setTitle_("Dictum")
        win.setTitlebarAppearsTransparent_(True)
        win.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(0.965, 0.957, 0.937, 1))
        win.setMinSize_(NSMakeSize(720, 500))
        win.setReleasedWhenClosed_(False)
        win.setFrameAutosaveName_("DictumHome")
        win.setDelegate_(self._bridge)
        conf = WKWebViewConfiguration.alloc().init()
        ucc = WKUserContentController.alloc().init()
        ucc.addScriptMessageHandler_name_(self._bridge, "dictum")
        conf.setUserContentController_(ucc)
        web = WKWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, w, h), conf)
        web.setValue_forKey_(False, "drawsBackground")
        web.setAutoresizingMask_(2 | 16)
        web.loadHTMLString_baseURL_(home_page.build("mac", tab), None)
        win.setContentView_(web)
        self._win, self._web = win, web
        self._stamps = (None, None)
        self._timer = AppHelper.callLater(1.0, self._tick)

    def _tick(self):
        if self._win is None:
            return
        import threading
        threading.Thread(target=self.tick, daemon=True).start()
        self._timer = AppHelper.callLater(1.0, self._tick)

    def _closed(self):
        self._stop()
        self._win = self._web = None

    # -- what HomeLogic needs --------------------------------------------------------------

    def _js(self, code):
        def run():
            if self._web is not None:
                self._web.evaluateJavaScript_completionHandler_(code, None)
        AppHelper.callAfter(run)

    def _play(self, path):
        def run():
            self._stop_now()
            sound = NSSound.alloc().initWithContentsOfFile_byReference_(path, True)
            if sound is None:
                return False
            self._sound = sound
            return bool(sound.play())
        return _main(run)

    def _stop_now(self):
        if self._sound is not None:
            self._sound.stop()
            self._sound = None

    def _stop(self):
        _main(self._stop_now)

    def _copy(self, text):
        return _main(inject.copy_text, text)

    def _open_url(self, url):
        subprocess.Popen(["open", url])

    def _open_file(self, path):
        subprocess.Popen(["open", "-t", path])

    def _open_setup(self, step):
        AppHelper.callAfter(self._setup, step)

    def _pick_csv(self):
        def run():
            panel = NSOpenPanel.openPanel()
            panel.setCanChooseFiles_(True)
            panel.setCanChooseDirectories_(False)
            panel.setAllowsMultipleSelection_(False)
            panel.setAllowedFileTypes_(["csv"])
            panel.setMessage_("Choose a .csv file of words to import")
            if panel.runModal() != 1:
                return None
            url = panel.URLs()[0] if panel.URLs() else None
            return str(url.path()) if url is not None else None
        return _main(run)

    def _autostart(self):
        return self._bundle.endswith(".app") and autostart.enabled(self._bundle)

    def _set_autostart(self, on):
        if self._bundle.endswith(".app"):
            autostart.set_enabled(self._bundle, on)

    def _hotkeys(self):
        return [(k, v[0]) for k, v in hotkey.KEYS.items()]

    def _hotkey_short(self):
        return _GLYPH.get(config.get("hotkey"), "your hotkey")

    def _settings_changed(self, name):
        AppHelper.callAfter(self._on_change, name)
        if name == "hotkey":
            self.event("info", self.info())

