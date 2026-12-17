"""
The character just left of the text cursor in the focused app, through UI
Automation, for the "smart space" (a leading space when dictating straight
after a word).

UI Automation talks to the other app, which may be slow or hung, so every
query runs on one dedicated COM thread and is given up after a short wait.
Any failure means "unknown", and the text is typed exactly as it is.
"""

import queue
import threading

_TIMEOUT = 0.15
_jobs = queue.Queue()
_thread = None
_lock = threading.Lock()


def _worker():
    import comtypes
    import comtypes.client
    comtypes.CoInitializeEx(comtypes.COINIT_APARTMENTTHREADED)
    try:
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        uia = comtypes.CoCreateInstance(U.CUIAutomation._reg_clsid_, interface=U.IUIAutomation,
                                        clsctx=comtypes.CLSCTX_INPROC_SERVER)
    except Exception:
        uia = None
    while True:
        reply = _jobs.get()
        try:
            reply.put(_before_caret(uia, U) if uia is not None else None)
        except Exception:
            reply.put(None)


def _before_caret(uia, U):
    el = uia.GetFocusedElement()
    if el is None:
        return None
    pattern = el.GetCurrentPattern(U.UIA_TextPatternId)
    if pattern is None:
        return None
    text = pattern.QueryInterface(U.IUIAutomationTextPattern)
    sel = text.GetSelection()
    if sel is None or sel.Length == 0:
        return None
    rng = sel.GetElement(0).Clone()
    rng.MoveEndpointByRange(U.TextPatternRangeEndpoint_End, rng, U.TextPatternRangeEndpoint_Start)
    moved = rng.MoveEndpointByUnit(U.TextPatternRangeEndpoint_Start, U.TextUnit_Character, -1)
    if moved == 0:
        return ""                              # the cursor is at the very start
    return rng.GetText(2)[:1] or None


def warm():
    """Start UI Automation in the background (its first start takes a second or two)."""
    global _thread
    with _lock:
        if _thread is None:
            _thread = threading.Thread(target=_worker, name="uia", daemon=True)
            _thread.start()


def char_before_caret():
    """'' at the start of a field, one character, or None if unknown."""
    warm()
    reply = queue.Queue()
    _jobs.put(reply)
    try:
        return reply.get(timeout=_TIMEOUT)
    except queue.Empty:
        return None
