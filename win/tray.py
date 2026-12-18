"""
The system tray icon and its menu: the same items, in the same order, as the
Mac menu bar menu.

pystray creates its hidden window on the thread that calls start(); Dictum's
UI thread runs the Win32 message loop that serves it. Menu clicks are handed
to the app through `act(name, value)`.
"""

import winreg

from PIL import Image, ImageDraw

import config

from . import hooks

def taskbar_is_dark():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "SystemUsesLightTheme")[0] == 0
    except OSError:
        return True                         # Windows 10 and 11 default to a dark taskbar


def mark_image(size=64, dark_taskbar=True):
    """The Dictum mark: a vermilion cursor and an arc of ink, on transparent."""
    ss = 4
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = s / 64.0
    d.rounded_rectangle((15 * u, 13 * u, 23 * u, 51 * u), radius=4 * u, fill=(232, 69, 44, 255))
    ink = (243, 241, 236, 255) if dark_taskbar else (20, 19, 17, 255)
    w = int(8 * u)
    r = 17 * u + w / 2                      # Pillow strokes inward: centre the stroke on radius 17
    d.arc((30 * u - r, 32 * u - r, 30 * u + r, 32 * u + r), 270, 90, fill=ink, width=w)
    for cy in (15, 49):                     # round caps on the arc
        d.ellipse((30 * u - w / 2, cy * u - w / 2, 30 * u + w / 2, cy * u + w / 2), fill=ink)
    return img.resize((size, size), Image.LANCZOS)


class Tray:
    def __init__(self, act, version):
        self._act = act
        self._version = version
        self._update = None
        self._icon = None

    def start(self):
        import pystray
        M = pystray.MenuItem

        def item(text, name, value=None, **kw):
            return M(text, lambda *_: self._act(name, value), **kw)

        menu = pystray.Menu(
            M(lambda _i: f"Hold {hooks.KEYS.get(config.get('hotkey'), hooks.KEYS['left_alt'])[0]} "
                         f"to dictate - double-tap to lock", None, enabled=False),
            pystray.Menu.SEPARATOR,
            item("Open Dictum", "home", "history", default=True),
            pystray.Menu.SEPARATOR,
            item("Paste last dictation", "paste_last"),
            item("Copy last dictation", "copy_last"),
            item("Retry last recording", "retry_last"),
            pystray.Menu.SEPARATOR,
            item("History", "home", "history"),
            item("Dictionary", "home", "dictionary"),
            item("Settings...", "home", "settings"),
            pystray.Menu.SEPARATOR,
            M(lambda _i: f"Restart to update to {self._update}" if self._update else f"Dictum {self._version}",
              lambda *_: self._act("restart", None), enabled=lambda _i: bool(self._update)),
            pystray.Menu.SEPARATOR,
            item("Quit Dictum", "quit"),
        )
        self._icon = pystray.Icon("Dictum", mark_image(64, taskbar_is_dark()), "Dictum", menu)
        self._icon.run_detached()
        self._icon.visible = True

    def refresh(self):
        if self._icon is not None:
            self._icon.update_menu()

    def update_ready(self, version):
        self._update = version
        self.refresh()
        if self._icon is not None:
            self._icon.notify(f"Dictum {version} is ready. Choose Restart to update in the tray menu.", "Dictum")

    def stop(self):
        if self._icon is not None:
            self._icon.visible = False
            self._icon.stop()
