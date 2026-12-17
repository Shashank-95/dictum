"""
Open Dictum when the user logs in.

  macOS     a LaunchAgent in ~/Library/LaunchAgents that opens the app bundle
            in the background
  Windows   the "Dictum" value under HKCU\\...\\CurrentVersion\\Run

Both are per-user and need no administrator rights. enabled(path) is True
only when the entry points at this copy of the app, so moving the app turns
it off rather than leaving a broken entry behind.
"""

import os
import plistlib
import sys

_LABEL = "app.dictum.Dictum"
_PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{_LABEL}.plist")
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def enabled(path):
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
                return winreg.QueryValueEx(k, "Dictum")[0] == f'"{path}"'
        except OSError:
            return False
    try:
        with open(_PLIST, "rb") as f:
            return plistlib.load(f).get("ProgramArguments", [])[-1:] == [path]
    except Exception:
        return False


def set_enabled(path, on):
    """Turn opening at login on or off for the app at `path`. Returns True on success."""
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
                if on:
                    winreg.SetValueEx(k, "Dictum", 0, winreg.REG_SZ, f'"{path}"')
                else:
                    try:
                        winreg.DeleteValue(k, "Dictum")
                    except FileNotFoundError:
                        pass
        elif on:
            os.makedirs(os.path.dirname(_PLIST), exist_ok=True)
            with open(_PLIST, "wb") as f:
                plistlib.dump({"Label": _LABEL, "ProgramArguments": ["/usr/bin/open", "-g", path],
                               "RunAtLoad": True}, f)
        elif os.path.exists(_PLIST):
            os.remove(_PLIST)
        return enabled(path) == on
    except Exception:
        return False
