"""
Global keyboard and mouse hooks on their own thread.

Windows removes a low-level hook that keeps it waiting (a few hundred
milliseconds), so the hook procedures here only classify the event, hand it
to the app through `post`, and return at once. Nothing slow ever runs on this
thread.

Alt as the dictation key: pressing and releasing Alt on its own normally
opens the menu bar of the focused app. When that happens during a dictation
gesture, the release is held back and replaced by an unassigned key followed
by the release, so the app sees "Alt plus something" and opens nothing.
Alt+Tab and every other Alt shortcut are untouched, except one: Esc pressed
while the hotkey is held means "cancel this dictation", so Dictum keeps that
Esc to itself. Otherwise Windows would read it as Alt+Esc and send the
focused window to the back, and the next dictation would land elsewhere.

Events this module injects carry MAGIC in dwExtraInfo and are ignored here, so
Dictum's own Ctrl+V never reaches its own hotkey logic.
"""

import ctypes
import threading

from . import w32

MAGIC = 0x44494354          # "DICT"

# name -> (label, virtual key, is an Alt key)
KEYS = {
    "left_alt":   ("Left Alt",   w32.VK_LMENU,    True),
    "right_alt":  ("Right Alt",  w32.VK_RMENU,    True),
    "right_ctrl": ("Right Ctrl", w32.VK_RCONTROL, False),
}
_ALTGR_FAKE_CTRL_SCAN = 0x21D   # the left Ctrl Windows sends ahead of AltGr


def send_keys(events):
    """events: list of (virtual key, is_up). Sent as one uninterruptible batch."""
    arr = (w32.INPUT * len(events))()
    for i, (vk, up) in enumerate(events):
        arr[i].type = w32.INPUT_KEYBOARD
        arr[i].u.ki = w32.KEYBDINPUT(vk, w32.MapVirtualKeyW(vk, 0), w32.KEYEVENTF_KEYUP if up else 0, 0, MAGIC)
    return w32.SendInput(len(events), arr, ctypes.sizeof(w32.INPUT)) == len(events)


class Hooks:
    """
    post(kind) is called for: "down", "up" (the hotkey), "other" (any other key
    while relevant), "escape", "mouse". `key_name` returns the current hotkey.
    """

    def __init__(self, post, key_name):
        self._post = post
        self._key_name = key_name
        self._thread = None
        self._tid = 0
        self._down = False          # our hotkey is physically held
        self._clean = False         # nothing else was pressed while it was held
        self._kproc = w32.HOOKPROC(self._on_key)      # kept alive: ctypes must not collect them
        self._mproc = w32.HOOKPROC(self._on_mouse)
        self._hooks = []
        self.ready = threading.Event()
        self.failed = False

    def start(self):
        self._thread = threading.Thread(target=self._run, name="hooks", daemon=True)
        self._thread.start()
        self.ready.wait(5)
        return not self.failed

    def stop(self):
        if self._tid:
            w32.PostThreadMessageW(self._tid, w32.WM_QUIT, 0, 0)

    def _run(self):
        self._tid = w32.GetCurrentThreadId()
        hmod = w32.GetModuleHandleW(None)
        k = w32.SetWindowsHookExW(w32.WH_KEYBOARD_LL, self._kproc, hmod, 0)
        m = w32.SetWindowsHookExW(w32.WH_MOUSE_LL, self._mproc, hmod, 0)
        self.failed = not (k and m)
        self._hooks = [h for h in (k, m) if h]
        self.ready.set()
        try:
            w32.message_loop()
        finally:
            for h in self._hooks:
                w32.UnhookWindowsHookEx(h)

    # -- hook procedures (keep them fast) -------------------------------------------------

    def _on_key(self, code, wparam, lparam):
        try:
            if code == w32.HC_ACTION:
                ev = ctypes.cast(lparam, ctypes.POINTER(w32.KBDLLHOOKSTRUCT)).contents
                if ev.dwExtraInfo != MAGIC and self._handle(wparam, ev):
                    return 1                          # swallowed: see the module notes
        except Exception:
            pass
        return w32.CallNextHookEx(None, code, wparam, lparam)

    def _handle(self, wparam, ev):
        """Returns True to swallow the event."""
        is_down = wparam in (w32.WM_KEYDOWN, w32.WM_SYSKEYDOWN)
        _label, vk, is_alt = KEYS.get(self._key_name(), KEYS["left_alt"])
        if ev.vkCode == w32.VK_LCONTROL and ev.scanCode == _ALTGR_FAKE_CTRL_SCAN:
            return False                              # part of AltGr, not a real key
        if ev.vkCode == vk:
            if is_down:
                if not self._down:                    # ignore auto-repeat
                    self._down, self._clean = True, True
                    self._post("down")
                return False
            was_clean = self._down and self._clean
            self._down = False
            self._post("up")
            if is_alt and was_clean:
                # Replace "Alt released alone" with "Alt + unassigned key, released".
                send_keys([(w32.VK_MASK, False), (w32.VK_MASK, True), (vk, True)])
                return True
            return False
        if ev.vkCode == w32.VK_ESCAPE and self._down:
            if is_down:                               # the app never sees this Esc, so the Alt press
                self._post("escape")                  # stays "clean" and its release is masked as usual
            return True                               # cancel, not Alt+Esc (see the module notes)
        if is_down:
            if self._down:
                self._clean = False
            self._post("escape" if ev.vkCode == w32.VK_ESCAPE else "other")
        return False

    def _on_mouse(self, code, wparam, lparam):
        try:
            if code == w32.HC_ACTION and wparam in (w32.WM_LBUTTONDOWN, w32.WM_RBUTTONDOWN, w32.WM_MBUTTONDOWN):
                if self._down:
                    self._clean = False
                self._post("mouse")
        except Exception:
            pass
        return w32.CallNextHookEx(None, code, wparam, lparam)
