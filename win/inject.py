"""
Text delivery into the focused app on Windows.

The text goes on the clipboard (marked so Windows clipboard history and cloud
clipboard leave it out), Ctrl+V is sent, and the user's clipboard is put back
a moment later unless they copied something new meanwhile.

Windows does not let an ordinary app type into an app running as
administrator. Rather than fail silently there, the text is left on the
clipboard and the caller tells the user to press Ctrl+V.

Same interface as the Mac module: insert(text) -> method or None,
copy_text(text), frontmost_app(), trusted(), set_logger(fn).
"""

import ctypes
import threading
import time

import config

from . import hooks, uia, w32

_log = print

# Clipboard formats that hold GDI handles rather than memory: they cannot be
# copied byte for byte. Windows re-creates them from the memory formats
# (CF_DIB for pictures) when they are asked for.
_GDI_FORMATS = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}
_MAX_SNAPSHOT = 64 * 1024 * 1024
_RESTORE_AFTER = 0.7


def set_logger(fn):
    global _log
    _log = fn


def trusted():
    """Windows needs no permission for this; kept for the shared interface."""
    return True


def frontmost_app():
    return w32.process_name(w32.foreground_pid())


_NAMES = {
    "chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox", "brave.exe": "Brave",
    "winword.exe": "Word", "excel.exe": "Excel", "powerpnt.exe": "PowerPoint", "outlook.exe": "Outlook",
    "olk.exe": "Outlook", "onenote.exe": "OneNote", "ms-teams.exe": "Teams", "teams.exe": "Teams",
    "code.exe": "VS Code", "windowsterminal.exe": "Terminal", "cmd.exe": "Command Prompt",
    "powershell.exe": "PowerShell", "pwsh.exe": "PowerShell", "explorer.exe": "File Explorer",
    "whatsapp.exe": "WhatsApp", "notepad.exe": "Notepad", "chatgpt.exe": "ChatGPT", "claude.exe": "Claude",
}


def frontmost_app_name():
    try:
        exe = (frontmost_app() or "").lower()
    except Exception:
        return ""
    if not exe:
        return ""
    if exe in _NAMES:
        return _NAMES[exe]
    stem = exe[:-4] if exe.endswith(".exe") else exe
    return stem.replace("_", " ").replace("-", " ").title()


# -- clipboard ------------------------------------------------------------------------------

def _open_clipboard():
    for _ in range(40):                    # another app may be holding it for a moment
        if w32.OpenClipboard(None):
            return True
        time.sleep(0.01)
    return False


def _set(fmt, data):
    h = w32.GlobalAlloc(w32.GMEM_MOVEABLE, max(1, len(data)))
    if not h:
        return False
    p = w32.GlobalLock(h)
    if not p:
        w32.GlobalFree(h)
        return False
    ctypes.memmove(p, data, len(data))
    w32.GlobalUnlock(h)
    if not w32.SetClipboardData(fmt, h):
        w32.GlobalFree(h)                  # ownership passes to Windows only on success
        return False
    return True


def copy_text(text, transient=False):
    if not _open_clipboard():
        return False
    try:
        w32.EmptyClipboard()
        ok = _set(w32.CF_UNICODETEXT, (text + "\0").encode("utf-16-le"))
        if ok and transient:
            zero = (0).to_bytes(4, "little")
            _set(w32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing"), b"\0")
            _set(w32.RegisterClipboardFormatW("CanIncludeInClipboardHistory"), zero)
            _set(w32.RegisterClipboardFormatW("CanUploadToCloudClipboard"), zero)
        return ok
    finally:
        w32.CloseClipboard()


def _snapshot():
    """Every memory-based format on the clipboard, or None if too large to keep."""
    if not _open_clipboard():
        return None
    items, total = [], 0
    try:
        fmt = w32.EnumClipboardFormats(0)
        while fmt:
            if fmt not in _GDI_FORMATS and not 0x300 <= fmt <= 0x3FF:
                h = w32.GetClipboardData(fmt)
                if h:
                    size = w32.GlobalSize(h)
                    p = w32.GlobalLock(h) if size else None
                    if p:
                        try:
                            items.append((fmt, ctypes.string_at(p, size)))
                            total += size
                        finally:
                            w32.GlobalUnlock(h)
                    if total > _MAX_SNAPSHOT:
                        _log("clipboard too large to keep; it will not be restored")
                        return None
            fmt = w32.EnumClipboardFormats(fmt)
    finally:
        w32.CloseClipboard()
    return items


# The user's own clipboard, saved while Dictum's text is on it, and the timer that
# puts it back. One lock covers save, paste and restore, so a dictation that lands
# while the previous one is still waiting to restore can never interleave with it.
_lock = threading.Lock()
_pending = {"timer": None, "items": None, "seq": None}


def _schedule_restore(items, seq):
    """Called with _lock held: put the user's clipboard back once the app has read ours."""
    def go():
        with _lock:
            if _pending["timer"] is not timer:
                return                         # a newer paste took over
            _pending["timer"] = _pending["items"] = _pending["seq"] = None
            if w32.GetClipboardSequenceNumber() != seq:
                return                         # the user copied something new meanwhile
            if not _open_clipboard():
                return
            try:
                w32.EmptyClipboard()
                for fmt, data in items or []:
                    _set(fmt, data)
            finally:
                w32.CloseClipboard()

    timer = threading.Timer(_RESTORE_AFTER, go)
    timer.daemon = True
    _pending.update(timer=timer, items=items, seq=seq)
    timer.start()


# -- typing ----------------------------------------------------------------------------------

_MODIFIERS = (w32.VK_LMENU, w32.VK_RMENU, w32.VK_LCONTROL, w32.VK_RCONTROL,
              w32.VK_LSHIFT, w32.VK_RSHIFT, w32.VK_LWIN, w32.VK_RWIN)
_MENU_KEYS = {w32.VK_LMENU, w32.VK_RMENU, w32.VK_LWIN, w32.VK_RWIN}


def _held_modifiers():
    return [vk for vk in _MODIFIERS if w32.GetAsyncKeyState(vk) & 0x8000]


_EDIT_CLASSES = ("edit", "richedit20w", "richedit50w", "richeditd2dpt")
_EM_GETSEL, _WM_GETTEXT, _WM_GETTEXTLENGTH = 0x00B0, 0x000D, 0x000E


def _char_before_caret_win32():
    """Standard Windows text boxes answer directly and at once. None if not one."""
    tid = w32.GetWindowThreadProcessId(w32.GetForegroundWindow(), None)
    info = w32.GUITHREADINFO(cbSize=ctypes.sizeof(w32.GUITHREADINFO))
    if not tid or not w32.GetGUIThreadInfo(tid, ctypes.byref(info)) or not info.hwndFocus:
        return None
    cls = ctypes.create_unicode_buffer(64)
    w32.GetClassNameW(info.hwndFocus, cls, 64)
    if cls.value.lower() not in _EDIT_CLASSES:
        return None

    def ask(msg, wparam, lparam, ms=100):
        res = w32.ULONG_PTR()
        ok = w32.SendMessageTimeoutW(info.hwndFocus, msg, wparam, lparam, w32.SMTO_ABORTIFHUNG, ms, ctypes.byref(res))
        return res.value if ok else None

    # EM_GETSEL answers in its return value (start in the low word), which, unlike a
    # pointer, crosses into another process intact. It only fits positions below 65536.
    length = ask(_WM_GETTEXTLENGTH, 0, 0)
    if length is None or length > 0xFFFF:
        return None
    sel = ask(_EM_GETSEL, 0, 0)
    if sel is None:
        return None
    start = sel & 0xFFFF
    if start == 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    if ask(_WM_GETTEXT, length + 1, ctypes.addressof(buf), 200) is None:
        return None
    return buf.value[start - 1] if start <= len(buf.value) else None


def _smart_space(text):
    """Add a leading space when dictating straight after a word."""
    if not text or text[0] in ".,;:!?)]}":
        return text
    try:
        before = _char_before_caret_win32()
    except Exception:
        before = None
    if before is None:
        before = uia.char_before_caret()
    if before and not before.isspace() and before not in "([{\"'/-":
        return " " + text
    return text


def insert(text):
    """Type `text` into the focused app. Returns the method used, or None."""
    if not text:
        return None
    pid = w32.foreground_pid()
    if not pid:
        copy_text(text)
        _log("no focused app; text left on clipboard")
        return None
    if w32.process_is_elevated(pid) and not w32.self_is_elevated():
        copy_text(text)
        _log("focused app runs as administrator; text left on clipboard")
        return None
    text = _smart_space(text)

    restore = bool(config.get("restore_clipboard"))
    with _lock:
        saved = None
        if restore:
            pending_is_ours = (_pending["timer"] is not None
                               and w32.GetClipboardSequenceNumber() == _pending["seq"])
            if _pending["timer"] is not None:
                _pending["timer"].cancel()
                _pending["timer"] = None
            # If the previous paste has not restored yet and Dictum's text is still the
            # latest thing on the clipboard, what that paste saved is the user's real
            # clipboard. If the user has copied something since, that is theirs instead.
            saved = _pending["items"] if pending_is_ours else _snapshot()
        if not copy_text(text, transient=restore):
            _log("could not write clipboard")
            return None
        seq = w32.GetClipboardSequenceNumber()
        # A modifier still held (the hotkey, say) would turn Ctrl+V into Ctrl+Alt+V:
        # release it in the same uninterruptible batch as the paste. No waiting.
        # Releasing Alt or Win on its own would open the menu bar or Start menu (and the
        # paste would go there), so tap the unassigned mask key first, as the hotkey does.
        held = _held_modifiers()
        events = [(w32.VK_MASK, False), (w32.VK_MASK, True)] if set(held) & _MENU_KEYS else []
        events += [(vk, True) for vk in held]
        events += [(w32.VK_CONTROL, False), (w32.VK_V, False), (w32.VK_V, True), (w32.VK_CONTROL, True)]
        if not hooks.send_keys(events):
            _log("paste failed; text left on clipboard")
            return None
        if restore and saved is not None:
            _schedule_restore(saved, seq)
    _log(f"insert ok (ctrl+v) in {frontmost_app() or 'unknown app'}")
    return "paste"
