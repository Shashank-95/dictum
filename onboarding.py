"""
The setup window on macOS: five short steps from first launch to first dictation.

  1. Microphone      one button, macOS asks, the step ticks itself
  2. Accessibility   opens the right pane in System Settings, ticks itself
  3. Groq key        a picture-led walkthrough; the key is picked up the moment
  4. Deepgram key    it is copied, checked live and stored in the Keychain
  5. Try it          a practice box to dictate into

The page is setup_page.py and the behaviour behind it is setup_logic.py, both
shared with Windows; this module is the window: a WKWebView and the bridge
between it and the Mac. All AppKit calls are on the main thread; slow work
runs on worker threads and reports back through AppHelper.callAfter.
"""

import subprocess

import objc
from AppKit import (
    NSApp, NSBackingStoreBuffered, NSColor, NSMenu, NSMenuItem, NSPasteboard,
    NSPasteboardTypeString, NSScreen, NSWindow,
)
from Foundation import NSMakeRect, NSObject
from PyObjCTools import AppHelper
from WebKit import WKUserContentController, WKWebView, WKWebViewConfiguration

import config
import inject
import setup_page
from setup_logic import SetupLogic
from version import SITE

_W, _H = 640.0, 760.0
_STYLE = 1 | 2 | 4 | (1 << 15)          # titled, closable, miniaturizable, full-size content
STEPS = setup_page.STEPS["mac"]

_LINKS = {
    "groq": "https://console.groq.com/keys",
    "deepgram": "https://console.deepgram.com/signup",
    "guide": SITE + "/guide#keys",
    "mic_settings": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
    "ax_settings": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
}


class _Bridge(NSObject):
    def initWithOwner_(self, owner):
        self = objc.super(_Bridge, self).init()
        if self is None:
            return None
        self._owner = owner
        return self

    def userContentController_didReceiveScriptMessage_(self, _controller, message):
        try:
            body = message.body()
            self._owner._on_message(str(body["action"]), dict(body))
        except Exception as e:
            print(f"[Dictum] setup message error: {e}", flush=True)

    def windowWillClose_(self, _note):
        self._owner._closed()

    def windowDidBecomeKey_(self, _note):
        self._owner._watch_clipboard()          # back from the browser: look at once


class Onboarding(SetupLogic):
    """Owns the setup window. One instance per app."""

    def __init__(self, on_change=None, log=print):
        super().__init__(STEPS, _LINKS, on_change, log)
        self._win = None
        self._web = None
        self._bridge = _Bridge.alloc().initWithOwner_(self)
        self._poll = None

    @property
    def visible(self):
        return self._win is not None

    def show(self, step=None):
        """Open the window (or bring it forward), optionally on a given step."""
        if self._win is None:
            self._build()
        if step is not None:
            self._step = int(step)
            self._js(f"dictum.go({int(step)})")
        self._push()
        NSApp.activateIgnoringOtherApps_(True)
        self._win.makeKeyAndOrderFront_(None)

    # -- window ------------------------------------------------------------------

    def _build(self):
        _ensure_edit_menu()
        screen = NSScreen.mainScreen().visibleFrame()
        x = screen.origin.x + (screen.size.width - _W) / 2.0
        y = screen.origin.y + (screen.size.height - _H) / 2.0 + 20
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, _W, _H), _STYLE, NSBackingStoreBuffered, False)
        win.setTitle_("Set up Dictum")
        win.setTitleVisibility_(1)
        win.setTitlebarAppearsTransparent_(True)
        win.setMovableByWindowBackground_(True)
        win.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(0.965, 0.957, 0.937, 1))
        win.setReleasedWhenClosed_(False)
        win.setDelegate_(self._bridge)

        conf = WKWebViewConfiguration.alloc().init()
        controller = WKUserContentController.alloc().init()
        controller.addScriptMessageHandler_name_(self._bridge, "dictum")
        conf.setUserContentController_(controller)
        web = WKWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, _W, _H), conf)
        web.setValue_forKey_(False, "drawsBackground")
        web.setAutoresizingMask_(2 | 16)
        web.loadHTMLString_baseURL_(setup_page.build("mac"), None)
        win.setContentView_(web)
        self._win, self._web = win, web
        self._ignore_current_clipboard()        # what was copied before does not count
        self._poll = AppHelper.callLater(1.0, self._tick)

    def _closed(self):
        self._win = self._web = None
        self._probing = False
        if config.keys_configured():
            config.put("onboarded", True)
        self._on_change()

    def _tick(self):
        if self._win is None:
            return
        self._push()
        self._watch_clipboard()
        self._poll = AppHelper.callLater(1.0, self._tick)

    # -- what SetupLogic needs from the platform ---------------------------------------

    def _js(self, code):
        if self._web is not None:
            self._web.evaluateJavaScript_completionHandler_(code, None)

    def _call_main(self, fn, *args):
        AppHelper.callAfter(fn, *args)

    def _clipboard(self):
        pb = NSPasteboard.generalPasteboard()
        text = pb.stringForType_(NSPasteboardTypeString)
        return pb.changeCount(), (str(text) if text is not None else None)

    def _open(self, url):
        subprocess.Popen(["open", url])

    def _close(self):
        if self._win is not None:
            self._win.close()

    def _focus(self):
        if self._win is not None:
            self._win.makeFirstResponder_(self._web)

    def _ax_trusted(self):
        return inject.trusted()

    def _ask_ax(self):
        from HIServices import AXIsProcessTrustedWithOptions
        AXIsProcessTrustedWithOptions({"AXTrustedCheckOptionPrompt": True})
        self._open(_LINKS["ax_settings"])

    def _watch_clipboard(self):
        if self._win is not None:
            super()._watch_clipboard()


def _ensure_edit_menu():
    """Cmd+V, Cmd+C and friends only work in a window when an Edit menu exists."""
    if NSApp.mainMenu() is not None and NSApp.mainMenu().itemWithTitle_("Edit") is not None:
        return
    bar = NSApp.mainMenu() or NSMenu.alloc().init()
    if NSApp.mainMenu() is None:
        app_item = NSMenuItem.alloc().init()
        app_menu = NSMenu.alloc().init()
        app_menu.addItemWithTitle_action_keyEquivalent_("Close Window", "performClose:", "w")
        app_item.setSubmenu_(app_menu)
        bar.addItem_(app_item)
    edit_item = NSMenuItem.alloc().init()
    edit = NSMenu.alloc().initWithTitle_("Edit")
    for title, action, key in (("Undo", "undo:", "z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
                               ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")):
        edit.addItemWithTitle_action_keyEquivalent_(title, action, key)
    edit_item.setSubmenu_(edit)
    bar.addItem_(edit_item)
    NSApp.setMainMenu_(bar)
