"""
The floating pill on Windows: a click-through, always-on-top layered window
above the taskbar on whichever screen the pointer is on.

What it shows and how it moves lives in pill_model.py (shared with the Mac);
pill_render.py paints it; this module owns the window and the frame timer.
Light or dark follows the Windows app theme.

All public methods must be called on the UI thread.
"""

import ctypes
import time
import winreg
from ctypes import wintypes

import pill_model as pm

from . import w32
from .pill_render import Renderer, measure, premultiplied_bgra

_TIMER = 1
_FRAME_MS = 16

_shcore = ctypes.WinDLL("shcore")
_GetDpiForMonitor = _shcore.GetDpiForMonitor
_GetDpiForMonitor.argtypes = [wintypes.HMONITOR, ctypes.c_int, ctypes.POINTER(wintypes.UINT),
                              ctypes.POINTER(wintypes.UINT)]
_GetDpiForMonitor.restype = ctypes.c_long


def apps_use_dark_theme():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


class Pill:
    """on_frame() is called on every frame while the pill is visible."""

    def __init__(self, on_frame=None):
        self.m = pm.PillModel(measure)
        self.m.key_glyph = "Alt"              # Windows fonts have no \u2325; the app sets the exact key
        self._on_frame = on_frame
        self._renderer = Renderer(1.0)
        self._timer = False
        self._last = 0.0
        self._hide_at = None
        self._pos = (0, 0)
        self._dib = None                     # (hbitmap, bits pointer, size)
        self._wndproc = w32.WNDPROC(self._proc)
        self.hwnd = w32.make_window(
            "DictumPill", self._wndproc,
            ex_style=(w32.WS_EX_LAYERED | w32.WS_EX_TRANSPARENT | w32.WS_EX_TOOLWINDOW
                      | w32.WS_EX_TOPMOST | w32.WS_EX_NOACTIVATE),
            style=w32.WS_POPUP)
        self._screen_dc = w32.GetDC(None)
        self._mem_dc = w32.CreateCompatibleDC(self._screen_dc)

    # -- public ------------------------------------------------------------------------

    def set_key_glyph(self, glyph):
        self.m.key_glyph = glyph

    def show_recording(self):
        self._show(pm.REC)

    def show_locked(self):
        self._show(pm.LOCK)

    def show_processing(self):
        self._show(pm.PROC)

    def show_message(self, text, seconds=2.4, warn=True):
        self._show(pm.MSG, text, warn)
        self._hide_at = time.time() + seconds

    def push_levels(self, levels):
        self.m.push_levels(levels)

    def hide(self):
        self._hide_at = None
        self.m.set_mode(None)

    @property
    def visible(self):
        return self._timer

    # -- internals -----------------------------------------------------------------------

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == w32.WM_TIMER and wparam == _TIMER:
            try:
                self._frame()
            except Exception as e:
                print(f"pill frame error: {e}", flush=True)
            return 0
        return w32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show(self, mode, msg="", warn=True):
        self._hide_at = None
        fresh = not self._timer
        if fresh:
            self._place()
            self.m.dark = apps_use_dark_theme()
        self.m.set_mode(mode, msg, warn)
        if fresh:
            self._last = time.time()
            self._timer = True
            w32.SetTimer(self.hwnd, _TIMER, _FRAME_MS, None)
            self._paint()
            w32.ShowWindow(self.hwnd, w32.SW_SHOWNOACTIVATE)
            w32.SetWindowPos(self.hwnd, w32.HWND_TOPMOST, 0, 0, 0, 0,
                             w32.SWP_NOMOVE | w32.SWP_NOSIZE | w32.SWP_NOACTIVATE)

    def _place(self):
        """Bottom centre of the work area (above the taskbar) of the pointer's screen."""
        pt = wintypes.POINT()
        w32.GetCursorPos(ctypes.byref(pt))
        mon = w32.MonitorFromPoint(pt, w32.MONITOR_DEFAULTTONEAREST)
        info = w32.MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        w32.GetMonitorInfoW(mon, ctypes.byref(info))
        dx, dy = wintypes.UINT(96), wintypes.UINT(96)
        _GetDpiForMonitor(mon, 0, ctypes.byref(dx), ctypes.byref(dy))
        scale = max(1.0, dx.value / 96.0)
        if abs(scale - self._renderer.scale) > 1e-3:
            self._renderer = Renderer(scale)
        w, h = self._renderer.size
        work = info.rcWork
        self._pos = (work.left + (work.right - work.left - w) // 2, work.bottom - h - int(6 * scale))

    def _frame(self):
        now = time.time()
        dt, self._last = now - self._last, now
        if self._on_frame is not None:
            try:
                self._on_frame()
            except Exception as e:
                print(f"frame callback error: {e}", flush=True)
        if self._hide_at is not None and now >= self._hide_at:
            self.hide()
        alive = self.m.step(dt)
        self._paint()
        if not alive:
            w32.KillTimer(self.hwnd, _TIMER)
            self._timer = False
            w32.ShowWindow(self.hwnd, w32.SW_HIDE)

    def _bitmap(self, size):
        if self._dib is not None and self._dib[2] == size:
            return self._dib
        if self._dib is not None:
            w32.DeleteObject(self._dib[0])
        bmi = w32.BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(w32.BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = size[0]
        bmi.bmiHeader.biHeight = -size[1]            # top-down rows
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bits = ctypes.c_void_p()
        hbm = w32.CreateDIBSection(self._screen_dc, ctypes.byref(bmi), w32.DIB_RGB_COLORS,
                                   ctypes.byref(bits), None, 0)
        w32.SelectObject(self._mem_dc, hbm)
        self._dib = (hbm, bits, size)
        return self._dib

    def _paint(self):
        img = self._renderer.render(self.m)
        if img is None:
            return
        hbm, bits, size = self._bitmap(img.size)
        data = premultiplied_bgra(img)
        ctypes.memmove(bits, data, len(data))
        blend = w32.BLENDFUNCTION(w32.AC_SRC_OVER, 0, int(round(255 * max(0.0, min(1.0, self.m.alpha)))),
                                  w32.AC_SRC_ALPHA)
        pos = wintypes.POINT(*self._pos)
        sz = wintypes.SIZE(*size)
        src = wintypes.POINT(0, 0)
        w32.UpdateLayeredWindow(self.hwnd, self._screen_dc, ctypes.byref(pos), ctypes.byref(sz), self._mem_dc,
                                ctypes.byref(src), 0, ctypes.byref(blend), w32.ULW_ALPHA)
