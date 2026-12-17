"""
First code to run inside Dictum.app. This file ships in the app bundle and
never changes between updates, which is what lets macOS keep the Microphone
and Accessibility permissions.

It picks the app code to run:

  1. the newest update in ~/Library/Application Support/Dictum/updates/ that
     is newer than the bundled code AND carries a valid signature from the
     publisher's key (update_key.pem, also in the bundle)
  2. otherwise the code bundled with the app

An update that fails to start is set aside and the previous code runs instead,
so a bad update can never lock anyone out.
"""

import os
import re
import runpy
import subprocess
import sys
import zipfile

RES = os.path.dirname(os.path.abspath(__file__))
SUPPORT = os.path.expanduser("~/Library/Application Support/Dictum")
UPDATES = os.path.join(SUPPORT, "updates")
KEY = os.path.join(RES, "update_key.pem")
BUNDLED = os.path.join(RES, "app")


def parse(v):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def bundled_version():
    scope = {}
    with open(os.path.join(BUNDLED, "version.py")) as f:
        exec(f.read(), scope)
    return scope["VERSION"]


def signed(path):
    sig = path[:-4] + ".sig"
    if not (os.path.exists(sig) and os.path.exists(KEY)):
        return False
    try:
        r = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-verify", KEY,
                            "-signature", sig, path], capture_output=True, timeout=20)
        return r.returncode == 0
    except Exception:
        return False


def pick():
    """Returns (path to put on sys.path, version, marker file or None)."""
    base = bundled_version()
    found = []
    try:
        for name in os.listdir(UPDATES):
            m = re.match(r"^dictum-(\d+(?:\.\d+)*)\.zip$", name)
            if m and parse(m.group(1)) > parse(base):
                found.append((parse(m.group(1)), m.group(1), os.path.join(UPDATES, name)))
    except OSError:
        pass
    for _, version, path in sorted(found, reverse=True):
        marker = path[:-4] + ".starting"
        if os.path.exists(marker):
            # It was started before and never reported ready: a bad update.
            for p in (path, path[:-4] + ".sig", marker):
                try:
                    os.replace(p, p + ".bad")
                except OSError:
                    pass
            continue
        try:
            ok = signed(path) and "app.py" in zipfile.ZipFile(path).namelist()
        except Exception:
            ok = False
        if ok:
            return path, version, marker
    return BUNDLED, base, None


path, version, marker = pick()
if marker:
    try:
        open(marker, "w").close()
    except OSError:
        pass
os.environ["DICTUM_STARTING_MARKER"] = marker or ""
os.environ["DICTUM_BUNDLED_VERSION"] = bundled_version()
sys.path.insert(0, path)
runpy.run_module("app", run_name="__main__", alter_sys=True)
