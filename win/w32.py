"""
The Win32 calls Dictum uses, declared once with exact types.

Every function gets argtypes and restype: without them ctypes passes 64-bit
handles as 32-bit ints and corrupts them, which is the classic source of
random crashes in ctypes code.
"""

import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
HCURSOR = wintypes.HANDLE

# -- messages, styles, constants ------------------------------------------------------

WM_DESTROY = 0x0002
WM_TIMER = 0x0113
WM_APP = 0x8000
WM_QUIT = 0x0012
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN = 0x0201, 0x0204, 0x0207
WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
HC_ACTION = 0
LLKHF_INJECTED = 0x10

WS_POPUP = 0x80000000
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_LAYERED = 0x8, 0x80, 0x80000
WS_EX_TRANSPARENT, WS_EX_NOACTIVATE = 0x20, 0x08000000
HWND_MESSAGE = wintypes.HWND(-3)
HWND_TOPMOST = wintypes.HWND(-1)
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x40
ULW_ALPHA = 0x2
AC_SRC_OVER, AC_SRC_ALPHA = 0x0, 0x1
DIB_RGB_COLORS = 0
MONITOR_DEFAULTTONEAREST = 2
ERROR_ALREADY_EXISTS = 183

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x2, 0x8

VK_BACK, VK_TAB, VK_RETURN, VK_ESCAPE = 0x08, 0x09, 0x0D, 0x1B
VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
VK_LSHIFT, VK_RSHIFT, VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU = 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5
VK_LWIN, VK_RWIN = 0x5B, 0x5C
VK_V = 0x56
VK_MASK = 0xE8           # unassigned: pressing it breaks "Alt alone", so no app menu opens

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION = 20

# -- structures -------------------------------------------------------------------------


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT), ("wParam", wintypes.WPARAM),
                ("lParam", wintypes.LPARAM), ("time", wintypes.DWORD), ("pt", wintypes.POINT)]


WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", HCURSOR), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


class TOKEN_ELEVATION_T(ctypes.Structure):
    _fields_ = [("TokenIsElevated", wintypes.DWORD)]


def _fn(lib, name, restype, *argtypes):
    f = getattr(lib, name)
    f.restype = restype
    f.argtypes = list(argtypes)
    return f


H, HW, UI, WP, LP, DW, BOOL, INT = (wintypes.HANDLE, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                     wintypes.LPARAM, wintypes.DWORD, wintypes.BOOL, ctypes.c_int)

# user32
SetWindowsHookExW = _fn(user32, "SetWindowsHookExW", H, INT, HOOKPROC, wintypes.HINSTANCE, DW)
UnhookWindowsHookEx = _fn(user32, "UnhookWindowsHookEx", BOOL, H)
CallNextHookEx = _fn(user32, "CallNextHookEx", LRESULT, H, INT, WP, LP)
GetMessageW = _fn(user32, "GetMessageW", BOOL, ctypes.POINTER(MSG), HW, UI, UI)
TranslateMessage = _fn(user32, "TranslateMessage", BOOL, ctypes.POINTER(MSG))
DispatchMessageW = _fn(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(MSG))
PostMessageW = _fn(user32, "PostMessageW", BOOL, HW, UI, WP, LP)
PostThreadMessageW = _fn(user32, "PostThreadMessageW", BOOL, DW, UI, WP, LP)
PostQuitMessage = _fn(user32, "PostQuitMessage", None, INT)
DefWindowProcW = _fn(user32, "DefWindowProcW", LRESULT, HW, UI, WP, LP)
RegisterClassExW = _fn(user32, "RegisterClassExW", wintypes.ATOM, ctypes.POINTER(WNDCLASSEXW))
CreateWindowExW = _fn(user32, "CreateWindowExW", HW, DW, wintypes.LPCWSTR, wintypes.LPCWSTR, DW,
                      INT, INT, INT, INT, HW, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
DestroyWindow = _fn(user32, "DestroyWindow", BOOL, HW)
ShowWindow = _fn(user32, "ShowWindow", BOOL, HW, INT)
SetWindowPos = _fn(user32, "SetWindowPos", BOOL, HW, HW, INT, INT, INT, INT, UI)
SetTimer = _fn(user32, "SetTimer", ULONG_PTR, HW, ULONG_PTR, UI, wintypes.LPVOID)
KillTimer = _fn(user32, "KillTimer", BOOL, HW, ULONG_PTR)
UpdateLayeredWindow = _fn(user32, "UpdateLayeredWindow", BOOL, HW, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                          ctypes.POINTER(wintypes.SIZE), wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                          wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), DW)
GetDC = _fn(user32, "GetDC", wintypes.HDC, HW)
ReleaseDC = _fn(user32, "ReleaseDC", INT, HW, wintypes.HDC)
GetCursorPos = _fn(user32, "GetCursorPos", BOOL, ctypes.POINTER(wintypes.POINT))
MonitorFromPoint = _fn(user32, "MonitorFromPoint", wintypes.HMONITOR, wintypes.POINT, DW)
GetMonitorInfoW = _fn(user32, "GetMonitorInfoW", BOOL, wintypes.HMONITOR, ctypes.POINTER(MONITORINFO))
GetDpiForWindow = _fn(user32, "GetDpiForWindow", UI, HW)
SendInput = _fn(user32, "SendInput", UI, UI, ctypes.POINTER(INPUT), INT)
MapVirtualKeyW = _fn(user32, "MapVirtualKeyW", UI, UI, UI)
GetForegroundWindow = _fn(user32, "GetForegroundWindow", HW)
GetWindowThreadProcessId = _fn(user32, "GetWindowThreadProcessId", DW, HW, ctypes.POINTER(DW))
GetAsyncKeyState = _fn(user32, "GetAsyncKeyState", wintypes.SHORT, INT)
GetGUIThreadInfo = _fn(user32, "GetGUIThreadInfo", BOOL, DW, ctypes.POINTER(GUITHREADINFO))
GetClassNameW = _fn(user32, "GetClassNameW", INT, HW, wintypes.LPWSTR, INT)
SendMessageTimeoutW = _fn(user32, "SendMessageTimeoutW", LRESULT, HW, UI, WP, LP, UI, UI, ctypes.POINTER(ULONG_PTR))
SMTO_ABORTIFHUNG = 0x2
OpenClipboard = _fn(user32, "OpenClipboard", BOOL, HW)
CloseClipboard = _fn(user32, "CloseClipboard", BOOL)
EmptyClipboard = _fn(user32, "EmptyClipboard", BOOL)
GetClipboardData = _fn(user32, "GetClipboardData", H, UI)
SetClipboardData = _fn(user32, "SetClipboardData", H, UI, H)
EnumClipboardFormats = _fn(user32, "EnumClipboardFormats", UI, UI)
RegisterClipboardFormatW = _fn(user32, "RegisterClipboardFormatW", UI, wintypes.LPCWSTR)
GetClipboardSequenceNumber = _fn(user32, "GetClipboardSequenceNumber", DW)
IsClipboardFormatAvailable = _fn(user32, "IsClipboardFormatAvailable", BOOL, UI)
try:
    SetProcessDpiAwarenessContext = _fn(user32, "SetProcessDpiAwarenessContext", BOOL, H)
except AttributeError:                    # before Windows 10 1703
    SetProcessDpiAwarenessContext = None

# kernel32
GetModuleHandleW = _fn(kernel32, "GetModuleHandleW", wintypes.HMODULE, wintypes.LPCWSTR)
GetCurrentThreadId = _fn(kernel32, "GetCurrentThreadId", DW)
GetCurrentProcess = _fn(kernel32, "GetCurrentProcess", H)
CreateMutexW = _fn(kernel32, "CreateMutexW", H, wintypes.LPVOID, BOOL, wintypes.LPCWSTR)
OpenProcess = _fn(kernel32, "OpenProcess", H, DW, BOOL, DW)
CloseHandle = _fn(kernel32, "CloseHandle", BOOL, H)
QueryFullProcessImageNameW = _fn(kernel32, "QueryFullProcessImageNameW", BOOL, H, DW, wintypes.LPWSTR,
                                 ctypes.POINTER(DW))
GlobalAlloc = _fn(kernel32, "GlobalAlloc", H, UI, ctypes.c_size_t)
GlobalLock = _fn(kernel32, "GlobalLock", wintypes.LPVOID, H)
GlobalUnlock = _fn(kernel32, "GlobalUnlock", BOOL, H)
GlobalSize = _fn(kernel32, "GlobalSize", ctypes.c_size_t, H)
GlobalFree = _fn(kernel32, "GlobalFree", H, H)

# gdi32
CreateCompatibleDC = _fn(gdi32, "CreateCompatibleDC", wintypes.HDC, wintypes.HDC)
DeleteDC = _fn(gdi32, "DeleteDC", BOOL, wintypes.HDC)
CreateDIBSection = _fn(gdi32, "CreateDIBSection", wintypes.HBITMAP, wintypes.HDC, ctypes.POINTER(BITMAPINFO),
                       UI, ctypes.POINTER(ctypes.c_void_p), H, DW)
SelectObject = _fn(gdi32, "SelectObject", wintypes.HGDIOBJ, wintypes.HDC, wintypes.HGDIOBJ)
DeleteObject = _fn(gdi32, "DeleteObject", BOOL, wintypes.HGDIOBJ)

# advapi32
OpenProcessToken = _fn(advapi32, "OpenProcessToken", BOOL, H, DW, ctypes.POINTER(H))
GetTokenInformation = _fn(advapi32, "GetTokenInformation", BOOL, H, INT, wintypes.LPVOID, DW, ctypes.POINTER(DW))

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = wintypes.HANDLE(-4)


def message_loop():
    """Run this thread's message loop until WM_QUIT."""
    msg = MSG()
    while GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        TranslateMessage(ctypes.byref(msg))
        DispatchMessageW(ctypes.byref(msg))


def make_window(class_name, wndproc, ex_style=0, style=0, parent=None):
    """Register a window class (once) and create a window of it."""
    hinst = GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = wndproc
    wc.hInstance = hinst
    wc.lpszClassName = class_name
    RegisterClassExW(ctypes.byref(wc))          # fails harmlessly if already registered
    return CreateWindowExW(ex_style, class_name, class_name, style, 0, 0, 0, 0, parent, None, hinst, None)


def process_is_elevated(pid):
    """True if the process runs as administrator; also True if Windows will not say."""
    h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return True
    try:
        token = wintypes.HANDLE()
        if not OpenProcessToken(h, TOKEN_QUERY, ctypes.byref(token)):
            return True
        try:
            elev = TOKEN_ELEVATION_T()
            size = DW()
            if not GetTokenInformation(token, TOKEN_ELEVATION, ctypes.byref(elev), ctypes.sizeof(elev),
                                       ctypes.byref(size)):
                return True
            return bool(elev.TokenIsElevated)
        finally:
            CloseHandle(token)
    finally:
        CloseHandle(h)


def self_is_elevated():
    token = wintypes.HANDLE()
    if not OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        return False
    try:
        elev = TOKEN_ELEVATION_T()
        size = DW()
        GetTokenInformation(token, TOKEN_ELEVATION, ctypes.byref(elev), ctypes.sizeof(elev), ctypes.byref(size))
        return bool(elev.TokenIsElevated)
    finally:
        CloseHandle(token)


def process_name(pid):
    """File name of a process's program, lower case, or ''."""
    h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = DW(1024)
        if not QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        CloseHandle(h)


def foreground_pid():
    hwnd = GetForegroundWindow()
    if not hwnd:
        return 0
    pid = DW()
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value
