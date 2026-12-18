"""
Windows desktop checks (run on a Windows desktop session, as on GitHub's
Windows machines). Real Win32: real key presses through SendInput, Notepad as
the target app, the real pill window, the real setup and Home windows. Screenshots
go to the folder given as the first argument.

  python tests/windows/test_win_desktop.py out_dir

What it proves: the hotkey sees Alt held, tapped and combined; a lone Alt tap
opens no app menu; other Alt shortcuts still work; text is typed into the
focused app with a smart leading space; the clipboard is restored and kept out
of clipboard history; the pill appears, animates and goes away; the setup
window renders. What it cannot prove: a real microphone or a person's voice.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "winshots")
os.makedirs(OUT, exist_ok=True)
HOME = tempfile.mkdtemp(prefix="dictum-desk-")
os.environ["APPDATA"] = HOME
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from PIL import ImageGrab

import config
from win import hooks, inject, w32
from win.pill import Pill

results = []
user32 = w32.user32
WM_GETTEXT, WM_GETTEXTLENGTH, WM_CLOSE, WM_SETTEXT = 0x000D, 0x000E, 0x0010, 0x000C
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.SendMessageW.restype = w32.LRESULT
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def key(vk, up=False):
    """A real-looking key event (not marked as Dictum's own)."""
    inp = w32.INPUT()
    inp.type = w32.INPUT_KEYBOARD
    inp.u.ki = w32.KEYBDINPUT(vk, w32.MapVirtualKeyW(vk, 0), w32.KEYEVENTF_KEYUP if up else 0, 0, 0)
    w32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(w32.INPUT))


def type_text(text):
    for ch in text:
        vk = user32.VkKeyScanW(ord(ch)) & 0xFF
        key(vk)
        key(vk, True)
        time.sleep(0.01)


def pump(seconds):
    """Run the message loop of this thread for a while (the pill and hooks need it)."""
    end = time.time() + seconds
    msg = w32.MSG()
    PeekMessageW = user32.PeekMessageW
    PeekMessageW.argtypes = [ctypes.POINTER(w32.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    while time.time() < end:
        while PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            w32.TranslateMessage(ctypes.byref(msg))
            w32.DispatchMessageW(ctypes.byref(msg))
        time.sleep(0.005)


def notepad():
    """A fresh Notepad with focus; returns (process, edit control)."""
    proc = subprocess.Popen(["notepad.exe"])
    for _ in range(100):
        time.sleep(0.1)
        top = user32.FindWindowW("Notepad", None)
        if top:
            break
    edit = None
    for cls in ("Edit", "RichEditD2DPT"):
        edit = user32.FindWindowExW(top, None, cls, None)
        if edit:
            break
    if not edit:                                   # the newer Notepad nests its editor
        inner = user32.FindWindowExW(top, None, "NotepadTextBox", None)
        edit = user32.FindWindowExW(inner, None, "RichEditD2DPT", None) if inner else None
    user32.SetForegroundWindow(top)
    time.sleep(0.5)
    return proc, top, edit


def set_text(edit, text):
    buf = ctypes.create_unicode_buffer(text)
    user32.SendMessageW(edit, WM_SETTEXT, 0, ctypes.addressof(buf))


def text_of(edit):
    n = user32.SendMessageW(edit, WM_GETTEXTLENGTH, 0, 0)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.SendMessageW(edit, WM_GETTEXT, n + 1, ctypes.addressof(buf))
    return buf.value.replace("\r\n", "\n")


def shot(name, rect=None):
    try:
        ImageGrab.grab(bbox=rect).save(os.path.join(OUT, name + ".png"))
    except Exception as e:
        print("screenshot failed:", e)


# -- 1. hotkey hook --------------------------------------------------------------------------
events = []
config.put("hotkey", "left_alt")
hk = hooks.Hooks(post=events.append, key_name=lambda: config.get("hotkey"))
check("keyboard and mouse hooks installed", hk.start())
proc, top, edit = notepad()
check("Notepad opened for typing", bool(edit), "no edit control found")

events.clear()
key(w32.VK_LMENU)
time.sleep(0.6)
key(w32.VK_LMENU, True)
time.sleep(0.3)
check("hold Alt: down then up", events[:2] == ["down", "up"], str(events))
type_text("a")
time.sleep(0.3)
check("lone Alt opened no menu (typing still reaches the text)", text_of(edit).endswith("a"), repr(text_of(edit)))

events.clear()
key(w32.VK_LMENU)
key(w32.VK_LMENU, True)
time.sleep(0.15)
key(w32.VK_LMENU)
key(w32.VK_LMENU, True)
time.sleep(0.3)
check("double tap: two downs and two ups", events.count("down") == 2 and events.count("up") == 2, str(events))
type_text("b")
time.sleep(0.3)
check("double tap opened no menu", text_of(edit).endswith("ab"), repr(text_of(edit)))

events.clear()
key(w32.VK_LMENU)
key(w32.VK_ESCAPE)
key(w32.VK_ESCAPE, True)
key(w32.VK_LMENU, True)
time.sleep(0.3)
check("Esc while holding is reported", "escape" in events, str(events))
check("Esc while holding Alt does not switch windows (no Alt+Esc)", w32.GetForegroundWindow() == top,
      "the focused window changed")
type_text("c")
time.sleep(0.3)
check("typing still reaches the same app after Alt+Esc", text_of(edit).endswith("c"), repr(text_of(edit)[-10:]))

events.clear()
set_text(edit, "one two")
key(w32.VK_CONTROL)
key(0x24)                                         # Home: put the caret at the start
key(0x24, True)
key(w32.VK_CONTROL, True)
key(w32.VK_LMENU)
key(0x27)                                         # Alt+Right: an ordinary Alt shortcut
key(0x27, True)
key(w32.VK_LMENU, True)
time.sleep(0.3)
check("Alt shortcut reported as another key", "other" in events, str(events))

events.clear()
config.put("hotkey", "right_ctrl")
key(w32.VK_RCONTROL)
time.sleep(0.4)
key(w32.VK_RCONTROL, True)
time.sleep(0.3)
check("Right Ctrl hotkey works when chosen", events[:2] == ["down", "up"], str(events))
config.put("hotkey", "left_alt")

events.clear()
hooks.send_keys([(0x41, False), (0x41, True)])
time.sleep(0.3)
check("Dictum's own key presses are ignored by its hook", "other" not in events, str(events))

# -- 2. typing into the app --------------------------------------------------------------------
from win import uia  # noqa: E402
uia.warm()                                         # as the app does at launch
config.put("restore_clipboard", True)
user32.SetForegroundWindow(top)
set_text(edit, "Hello")
key(w32.VK_CONTROL)
key(0x23)                                         # Ctrl+End: caret after "Hello"
key(0x23, True)
key(w32.VK_CONTROL, True)
time.sleep(0.2)
inject.copy_text("ORIGINAL CLIPBOARD")
before_seq = w32.GetClipboardSequenceNumber()
method = inject.insert("world, typed by Dictum.")
time.sleep(0.5)
typed = text_of(edit)
check("text typed into the focused app", method == "paste" and "world, typed by Dictum." in typed, repr(typed))
check("smart space added after a word", typed == "Hello world, typed by Dictum.", repr(typed))
excl = w32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
time.sleep(1.0)
from win.setup_win import read_clipboard  # noqa: E402
check("clipboard restored afterwards", read_clipboard()[1] == "ORIGINAL CLIPBOARD", repr(read_clipboard()[1]))
inject.copy_text("probe", transient=True)
check("Dictum's text is kept out of clipboard history", w32.IsClipboardFormatAvailable(excl))
check("program name of the focused app", inject.frontmost_app() in ("notepad.exe",), inject.frontmost_app())

set_text(edit, "")
inject.insert("Start of a note.")
time.sleep(0.4)
check("no space added at the start of a field", text_of(edit) == "Start of a note.", repr(text_of(edit)))

set_text(edit, "")
inject.copy_text("USER CLIPBOARD")
inject.insert("First.")
time.sleep(0.2)                                   # the second lands before the first has restored
inject.insert("Second.")
time.sleep(1.3)
check("back-to-back dictations both land, in order", text_of(edit) == "First. Second.", repr(text_of(edit)))
check("back-to-back dictations restore the user's clipboard", read_clipboard()[1] == "USER CLIPBOARD",
      repr(read_clipboard()[1]))

# Stopping a hands-free dictation is an Alt press: text can be typed while Alt is still down.
set_text(edit, "")
key(w32.VK_LMENU)
time.sleep(0.05)
inject.insert("Typed under Alt.")
time.sleep(0.1)
key(w32.VK_LMENU, True)
time.sleep(0.3)
type_text("z")
time.sleep(0.3)
check("text typed while Alt is held lands, and no menu opens", text_of(edit) == "Typed under Alt.z",
      repr(text_of(edit)))

# -- 3. the pill ---------------------------------------------------------------------------------
frames = []
pill = Pill(on_frame=lambda: frames.append(time.time()))
levels = threading.Event()
pill.show_recording()
for i in range(60):
    pill.push_levels([0.3 + 0.6 * abs(((i * 7) % 10) - 5) / 5])
    pump(1 / 30)
r = wintypes.RECT()
user32.GetWindowRect(pill.hwnd, ctypes.byref(r))
check("pill window shown", user32.IsWindowVisible(pill.hwnd))
check("pill animates at a smooth rate", len(frames) > 50, f"{len(frames)} frames in 2 s")
shot("pill_recording", (r.left - 20, r.top - 20, r.right + 20, r.bottom + 20))
pill.show_locked()
pump(3.2)
shot("pill_locked", (r.left - 20, r.top - 20, r.right + 20, r.bottom + 20))
pill.show_processing()
pump(1.0)
shot("pill_thinking", (r.left - 20, r.top - 20, r.right + 20, r.bottom + 20))
pill.show_message("Copied - press Ctrl+V to paste", seconds=1.0)
pump(0.6)
shot("pill_message", (r.left - 20, r.top - 20, r.right + 20, r.bottom + 20))
pump(1.5)
check("pill hides itself after a message", not pill.visible and not user32.IsWindowVisible(pill.hwnd))
check("pill sits above the taskbar, centred", r.bottom > 0 and abs((r.left + r.right) / 2 - user32.GetSystemMetrics(0) / 2) < 40,
      f"rect {r.left},{r.top},{r.right},{r.bottom}")

user32.PostMessageW(top, WM_CLOSE, 0, 0)
time.sleep(0.5)
subprocess.run(["taskkill", "/IM", "notepad.exe", "/F"], capture_output=True)
hk.stop()

# -- 4. the setup window ------------------------------------------------------------------------
env = dict(os.environ, APPDATA=HOME)


def page_drawn(win, name):
    """Screenshot the window; count dark (text) pixels in its body."""
    r = wintypes.RECT()
    user32.GetWindowRect(win, ctypes.byref(r))
    shot(name, (r.left, r.top, r.right, r.bottom))
    try:
        from PIL import Image
        img = Image.open(os.path.join(OUT, name + ".png")).convert("L")
        w_, h_ = img.size
        body = img.crop((int(w_ * 0.1), int(h_ * 0.15), int(w_ * 0.9), int(h_ * 0.8)))
        return sum(1 for v in body.getdata() if v < 120)
    except Exception:
        return 0


for step in (0, 1, 3):
    p = subprocess.Popen([sys.executable, "-m", "win.main", "--setup", str(step)], cwd=ROOT, env=env)
    # WebView2 can fail its first start; the window then reopens itself in a fresh
    # process. Wait for a window whose page has rendered, through one reopen.
    win, dark, started = None, 0, time.time()
    while time.time() - started < 60:
        time.sleep(0.5)
        found = user32.FindWindowW(None, "Set up Dictum")
        if not found:
            continue
        win = found
        if time.time() - started < 3:
            continue
        user32.SetForegroundWindow(win)
        time.sleep(0.3)
        dark = page_drawn(win, f"setup_step{step + 1}")
        if dark > 500:
            break
    check(f"setup window opens on step {step + 1}", bool(win), f"after {time.time() - started:.0f} s")
    if win:
        check(f"setup window shows its page (step {step + 1})", dark > 500, f"{dark} dark pixels")
        if step == 0:
            second = subprocess.Popen([sys.executable, "-m", "win.main", "--setup", "2"], cwd=ROOT, env=env)
            second.wait(timeout=30)
            check("a second setup window is not opened", second.returncode == 0)
        user32.PostMessageW(win, WM_CLOSE, 0, 0)
    try:
        p.wait(timeout=20)
    except subprocess.TimeoutExpired:
        p.kill()
    check(f"setup window closes cleanly (step {step + 1})", p.returncode == 0, f"exit {p.returncode}")
    for _ in range(40):                           # a reopened window is a separate process
        left = user32.FindWindowW(None, "Set up Dictum")
        if not left:
            break
        user32.PostMessageW(left, WM_CLOSE, 0, 0)
        time.sleep(0.5)

# -- 5. the Home window (History, Dictionary, Settings) --------------------------------------------
import json  # noqa: E402

import dictionary  # noqa: E402
import library  # noqa: E402
import transcribe  # noqa: E402
import numpy as np  # noqa: E402

config.put("history", True)
silent = transcribe.to_wav(np.zeros(16000, dtype=np.int16))
for k, text in enumerate(["Send the Q3 deck to Aarav and Meenakshi.", "Kal ki meeting cancel kar do.", "Three things for tomorrow."]):
    eid = library.new_id(time.time() - k * 3600)
    library.save_audio(eid, silent)
    library.add({"id": eid, "t": time.time() - k * 3600, "text": text, "raw": text.lower(), "app": "Notepad",
                 "status": "ok", "engine": "groq", "seconds": 1.0})
dictionary.add("GroMo", "gro mo")
dictionary.add("Meenakshi")
result_file = os.path.join(HOME, "home-test.json")
home_env = dict(env, DICTUM_HOME_TEST=result_file)
p = subprocess.Popen([sys.executable, "-m", "win.main", "--home", "history"], cwd=ROOT, env=home_env)
win, started = None, time.time()
while time.time() - started < 60 and not win:
    time.sleep(0.5)
    win = user32.FindWindowW(None, "Dictum")
check("Home window opens", bool(win), f"after {time.time() - started:.0f} s")
if win:
    time.sleep(2.5)
    dark = page_drawn(win, "home_history")
    check("Home window shows its page", dark > 500, f"{dark} dark pixels")
    second = subprocess.Popen([sys.executable, "-m", "win.main", "--home", "settings"], cwd=ROOT, env=env)
    second.wait(timeout=30)
    check("a second Home window is not opened", second.returncode == 0 and bool(user32.FindWindowW(None, "Dictum")))
try:
    p.wait(timeout=90)
except subprocess.TimeoutExpired:
    p.kill()
check("Home window finishes its checks and closes cleanly", p.returncode == 0, f"exit {p.returncode}")
if p.returncode != 0:
    tail = open(config.LOG_FILE, encoding="utf-8").read().splitlines()[-60:] if os.path.exists(config.LOG_FILE) else []
    for line in tail:
        print("   home log:", line[:300])
try:
    for name, ok, detail in json.load(open(result_file, encoding="utf-8")):
        check("Home: " + name, ok, detail)
except (OSError, ValueError) as e:
    check("Home window reported its checks", False, repr(e))

log = open(config.LOG_FILE, encoding="utf-8").read() if os.path.exists(config.LOG_FILE) else ""
bad_lines = [line for line in log.splitlines() if ("error" in line.lower() or "exception" in line.lower())]
recovered = log.count("web view did not start; reopening")
if recovered:
    print(f"   note: the setup window reopened itself {recovered} time(s) after a failed WebView2 start")
    bad_lines = [line for line in bad_lines if "WebView2 initialization failed" not in line
                 and "(0x80004004)" not in line and "ThrowExceptionForHR" not in line
                 and "End of stack trace" not in line and "ExceptionDispatchInfo" not in line]
for line in bad_lines[:40]:
    print("   log:", line[:300])
check("no errors in the log", not bad_lines, f"{len(bad_lines)} lines")
bad = sum(1 for _, ok, _ in results if not ok)
print(f"\n{len(results)} checks, {bad} failed")
sys.exit(1 if bad else 0)
