"""
Which source files make up Dictum for Windows, in one place for the build,
the update package and the tests. Shared modules plus the win package; the
Mac-only modules (app, indicator, inject, onboarding) are left out.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHARED = ["audio.py", "autostart.py", "cleanup.py", "config.py", "controller.py", "dictionary.py", "hinglish.py",
          "home_logic.py", "home_page.py", "hotkey.py", "keychain.py", "keys.py", "library.py", "pill_model.py",
          "setup_logic.py", "setup_page.py", "transcribe.py", "updater.py", "version.py"]
WIN = sorted("win/" + f for f in os.listdir(os.path.join(ROOT, "win")) if f.endswith(".py"))
ALL = SHARED + WIN
OWN_MODULES = {f[:-3] for f in SHARED} | {"win"}

if __name__ == "__main__":
    print("\n".join(ALL))
