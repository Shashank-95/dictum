"""
Keeps the app code current without reinstalling.

The website publishes latest.json (latest-win.json for Windows). When a newer
version exists, its zip and signature are downloaded into the updates folder.
Nothing is run from here: at the next launch boot.py checks the signature
against the publisher's key that ships in the app, and only then uses it.
"""

import os
import re
import sys
import threading
import time

import requests

import config
from version import SITE, VERSION

UPDATES = os.path.join(config.CONFIG_DIR, "updates")
_CHECK_EVERY = 24 * 3600
# Each platform has its own code package; the Mac names are the originals.
PREFIX, LATEST = ("dictum-win-", "latest-win.json") if sys.platform == "win32" else ("dictum-", "latest.json")


def parse(v):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def confirm_started():
    """Tell boot.py this code started fine, so it is trusted on later launches."""
    marker = os.environ.get("DICTUM_STARTING_MARKER")
    if marker:
        try:
            os.remove(marker)
        except OSError:
            pass


def waiting():
    """Version of a downloaded update newer than the running code, or None."""
    best = None
    try:
        for name in os.listdir(UPDATES):
            m = re.match("^" + re.escape(PREFIX) + r"(\d+(?:\.\d+)*)\.zip$", name)
            if m and parse(m.group(1)) > parse(VERSION):
                if os.path.exists(os.path.join(UPDATES, name[:-4] + ".sig")):
                    if best is None or parse(m.group(1)) > parse(best):
                        best = m.group(1)
    except OSError:
        pass
    return best


def check(log=lambda m: None):
    """Download the latest version if it is newer. Returns its version or None."""
    try:
        info = requests.get(SITE + "/updates/" + LATEST, timeout=(5, 15)).json()
        latest = str(info["version"])
        if not re.match(r"^\d+(\.\d+)*$", latest) or parse(latest) <= parse(VERSION):
            return waiting()
        os.makedirs(UPDATES, exist_ok=True)
        dest = os.path.join(UPDATES, f"{PREFIX}{latest}.zip")
        if os.path.exists(dest) and os.path.exists(dest[:-4] + ".sig"):
            return latest
        if os.path.exists(dest + ".bad"):
            return waiting()                     # this version already failed here
        base = SITE + "/updates/"
        for suffix in (".sig", ".zip"):
            r = requests.get(base + f"{PREFIX}{latest}{suffix}", timeout=(5, 60))
            r.raise_for_status()
            tmp = dest[:-4] + suffix + ".part"
            with open(tmp, "wb") as f:
                f.write(r.content)
            os.replace(tmp, dest[:-4] + suffix)
        log(f"update {latest} downloaded")
        return latest
    except Exception as e:
        log(f"update check failed: {type(e).__name__}")
        return waiting()


def watch(on_ready, log=lambda m: None):
    """Check now and once a day, in the background. on_ready(version) when one is waiting."""
    def loop():
        time.sleep(20)                           # stay out of the way at launch
        while True:
            version = check(log)
            if version:
                on_ready(version)
            time.sleep(_CHECK_EVERY)
    threading.Thread(target=loop, daemon=True).start()
