"""
Text delivery into the focused app.

  1. Accessibility insert at the cursor, in Apple's own text apps where it is
     known to work - the clipboard is not touched
  2. Cmd+V everywhere else - the clipboard is borrowed, then restored

Without Accessibility permission neither is possible: the text is left on the
clipboard and the caller tells the user to paste it.

Must be called on the main thread.
"""

import time

from AppKit import (
    NSPasteboard, NSPasteboardItem, NSPasteboardTypeString, NSWorkspace,
)
from Foundation import NSData, NSTimer
from Quartz import (
    CGEventCreateKeyboardEvent, CGEventSetFlags, CGEventPost,
    CGEventSourceCreate, kCGEventSourceStateHIDSystemState,
    kCGHIDEventTap, kCGEventFlagMaskCommand,
)

import config

try:
    from HIServices import (
        AXUIElementCreateSystemWide, AXUIElementCopyAttributeValue,
        AXUIElementSetAttributeValue, AXIsProcessTrusted, AXValueGetValue,
        kAXFocusedUIElementAttribute, kAXSelectedTextAttribute,
        kAXSelectedTextRangeAttribute, kAXValueAttribute, kAXRoleAttribute,
        kAXValueCFRangeType,
    )
    _HAS_AX = True
except ImportError:
    _HAS_AX = False

_log = print


def set_logger(fn):
    global _log
    _log = fn


# Apps whose text fields take an Accessibility insert reliably. Everything
# else (browsers, Electron, terminals, unknown apps) gets a real Cmd+V: many
# of them accept the Accessibility write and silently insert nothing.
_AX_APPS = {
    "com.apple.Notes", "com.apple.TextEdit", "com.apple.mail",
    "com.apple.MobileSMS", "com.apple.reminders", "com.apple.iWork.Pages",
    "com.apple.dt.Xcode",
}

# Tells clipboard managers not to keep the borrowed clipboard in their history.
_TRANSIENT = "org.nspasteboard.TransientType"


def frontmost_bundle_id():
    try:
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return app.bundleIdentifier() or ""
    except Exception:
        return ""


def trusted():
    return bool(_HAS_AX and AXIsProcessTrusted())


frontmost_app = frontmost_bundle_id         # the name the shared controller uses


def frontmost_app_name():
    try:
        return str(NSWorkspace.sharedWorkspace().frontmostApplication().localizedName() or "")
    except Exception:
        return ""


def copy_text(text, transient=False):
    pb = NSPasteboard.generalPasteboard()
    pb.clearContents()
    ok = bool(pb.setString_forType_(text, NSPasteboardTypeString))
    if ok and transient:
        pb.setData_forType_(NSData.data(), _TRANSIENT)
    return ok


# -- focused element helpers -----------------------------------------------

def _focused():
    if not trusted():
        return None
    err, el = AXUIElementCopyAttributeValue(
        AXUIElementCreateSystemWide(), kAXFocusedUIElementAttribute, None)
    return el if err == 0 else None


def _char_before_cursor(el):
    """The character just left of the cursor, '' at the start, None if unknown."""
    try:
        err, rng = AXUIElementCopyAttributeValue(el, kAXSelectedTextRangeAttribute, None)
        if err != 0 or rng is None:
            return None
        ok, cf = AXValueGetValue(rng, kAXValueCFRangeType, None)
        if not ok:
            return None
        loc = cf.location
        if loc <= 0:
            return ""
        err, val = AXUIElementCopyAttributeValue(el, kAXValueAttribute, None)
        if err != 0 or val is None:
            return None
        val = str(val)
        return val[loc - 1] if loc <= len(val) else None
    except Exception:
        return None


def _smart_space(text, el):
    """Add a leading space when dictating straight after a word."""
    if el is None or not text:
        return text
    before = _char_before_cursor(el)
    if before and not before.isspace() and before not in "([{\"'/-" \
            and text[0] not in ".,;:!?)]}":
        return " " + text
    return text


# -- clipboard borrow / restore ----------------------------------------------

def _snapshot():
    pb = NSPasteboard.generalPasteboard()
    items = []
    try:
        for it in pb.pasteboardItems() or []:
            saved = {}
            for t in it.types():
                d = it.dataForType_(t)
                if d is not None:
                    saved[t] = d
            if saved:
                items.append(saved)
    except Exception:
        pass
    return items


_pending = {"timer": None, "items": None, "count": None}


def _saved_clipboard():
    """
    The user's clipboard to put back after this paste. If the previous paste has
    not restored yet and Dictum's text is still the latest thing on the clipboard,
    what that paste saved is the user's real clipboard; if the user has copied
    something since, that is theirs instead.
    """
    pb = NSPasteboard.generalPasteboard()
    ours = _pending["timer"] is not None and pb.changeCount() == _pending["count"]
    if _pending["timer"] is not None:
        _pending["timer"].invalidate()
        _pending["timer"] = None
    return _pending["items"] if ours else _snapshot()


def _restore_later(items, delay=0.7):
    """Put the user's clipboard back once the target app has read ours."""
    count = NSPasteboard.generalPasteboard().changeCount()

    def _go(_timer):
        _pending["timer"] = _pending["items"] = _pending["count"] = None
        pb = NSPasteboard.generalPasteboard()
        if pb.changeCount() != count:
            return                      # user copied something new meanwhile
        pb.clearContents()
        if items:
            objs = []
            for saved in items:
                it = NSPasteboardItem.alloc().init()
                for t, d in saved.items():
                    it.setData_forType_(d, t)
                objs.append(it)
            pb.writeObjects_(objs)

    _pending["items"], _pending["count"] = items, count
    _pending["timer"] = NSTimer.scheduledTimerWithTimeInterval_repeats_block_(delay, False, _go)


# -- strategies ----------------------------------------------------------------

def _ax_insert(el, text):
    if el is None:
        return False
    err, role = AXUIElementCopyAttributeValue(el, kAXRoleAttribute, None)
    if role not in ("AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"):
        return False
    return AXUIElementSetAttributeValue(el, kAXSelectedTextAttribute, text) == 0


def _cmd_v():
    src = CGEventSourceCreate(kCGEventSourceStateHIDSystemState)
    down = CGEventCreateKeyboardEvent(src, 9, True)
    up = CGEventCreateKeyboardEvent(src, 9, False)
    if down is None or up is None:
        return False
    # Flags are set explicitly, so a hotkey still held down does not turn
    # this into Option+Cmd+V.
    CGEventSetFlags(down, kCGEventFlagMaskCommand)
    CGEventSetFlags(up, kCGEventFlagMaskCommand)
    CGEventPost(kCGHIDEventTap, down)
    time.sleep(0.03)
    CGEventPost(kCGHIDEventTap, up)
    return True


def insert(text):
    """Type `text` into the focused app. Returns the method used, or None."""
    if not text:
        return None
    if not trusted():
        copy_text(text)
        _log("no accessibility permission; text left on clipboard")
        return None
    bundle = frontmost_bundle_id()
    try:
        el = _focused()
    except Exception:
        el = None
    text = _smart_space(text, el)

    if bundle in _AX_APPS:
        try:
            if _ax_insert(el, text):
                _log(f"insert ok (accessibility) in {bundle}")
                return "ax"
        except Exception as e:
            _log(f"accessibility insert failed: {e}")

    restore = bool(config.get("restore_clipboard"))
    saved = _saved_clipboard() if restore else None
    if not copy_text(text, transient=restore):
        _log("could not write clipboard")
        return None
    try:
        pasted = _cmd_v()
    except Exception as e:
        _log(f"paste failed: {e}")
        pasted = False
    if not pasted:
        _log("paste failed; text left on clipboard")
        return None
    _log(f"insert ok (cmd+v) in {bundle}")
    if restore:
        _restore_later(saved)
    return "paste"
