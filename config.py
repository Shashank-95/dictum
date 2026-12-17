"""
Dictum configuration.

Everything lives in one folder: ~/Library/Application Support/Dictum on a Mac,
%APPDATA%\\Dictum on Windows :
  config.json      settings (owner-only permissions)
  dictionary.txt   personal vocabulary, one term per line
  history.jsonl    recent dictations (so nothing is ever lost)
  last.wav         audio of the most recent recording (for Retry)
  dictum.log       diagnostics (never contains what you said)
  updates/         downloaded code updates (see updater.py)

API keys are kept in the macOS Keychain or Windows Credential Manager
(see keychain.py).
"""

import json
import os
import shutil
import sys
import threading
import time

import keychain

if sys.platform == "win32":
    CONFIG_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Dictum")
else:
    CONFIG_DIR = os.path.expanduser("~/Library/Application Support/Dictum")
CONFIG_FILE  = os.path.join(CONFIG_DIR, "config.json")
DICT_FILE    = os.path.join(CONFIG_DIR, "dictionary.txt")
HISTORY_FILE = os.path.join(CONFIG_DIR, "history.jsonl")
LAST_AUDIO   = os.path.join(CONFIG_DIR, "last.wav")
LOG_FILE     = os.path.join(CONFIG_DIR, "dictum.log")
_OLD_DIR     = os.path.expanduser("~/.voicetype")       # the app's earlier name

DEFAULTS = {
    "hotkey":            "left_alt" if sys.platform == "win32" else "left_option",   # see hotkey.KEYS
    "language":          "en",            # "en" or "hinglish"
    "cleanup":           True,            # LLM clean-up pass
    "restore_clipboard": True,
    "history":           True,
    "onboarded":         False,           # setup window completed
    "mic_ok":            False,           # the microphone has been heard at least once
}

_DICT_TEMPLATE = """\
# Dictum dictionary - names and words it should always spell correctly.
# One per line. Save the file; changes apply to the next dictation.
#
# Optional fixed replacement:   heard wrong => Written Right
"""

_lock = threading.Lock()


_cache = {"stamp": None, "cfg": {}}


def _load():
    """The config file, re-read only when it has changed on disk."""
    try:
        st = os.stat(CONFIG_FILE)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return {}
    if stamp != _cache["stamp"]:
        try:
            with open(CONFIG_FILE, "r") as f:
                _cache["cfg"] = json.load(f)
            _cache["stamp"] = stamp
        except Exception:
            return {}
    return _cache["cfg"]


def _save(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG_FILE)
    _cache["stamp"] = None


def secure():
    """Keys and history are private: owner read/write only."""
    for p in (CONFIG_FILE, HISTORY_FILE, LAST_AUDIO, LOG_FILE):
        try:
            if os.path.exists(p):
                os.chmod(p, 0o600)
        except Exception:
            pass
    try:
        os.chmod(CONFIG_DIR, 0o700)
    except Exception:
        pass


# -- keys ------------------------------------------------------------------

_KEYS = ("groq", "deepgram")
_key_cache = {}
# Reading the Mac Keychain starts a process, so keys are remembered. Windows
# Credential Manager is a direct call; reading it every time lets the running
# app see a key the setup window (a separate process there) has just saved.
_CACHE_KEYS = sys.platform != "win32"


def get_key(name):
    """An API key, or None."""
    in_file = _load().get(name)                 # only before migrate(), and in tests
    if in_file:
        return in_file
    if not _CACHE_KEYS:
        return keychain.get(name)
    if name not in _key_cache:
        _key_cache[name] = keychain.get(name)
    return _key_cache[name]


def set_key(name, value):
    """Store a key in the system's secret store; None removes it."""
    with _lock:
        if value:
            if not keychain.put(name, value):
                raise RuntimeError("could not store the key")
        else:
            keychain.delete(name)
        _key_cache[name] = value or None
        cfg = dict(_load())
        if cfg.pop(name, None) is not None:
            _save(cfg)


def keys_configured():
    """One speech engine is enough to run (Groq covers speech and clean-up)."""
    return any(get_key(k) for k in _KEYS)


def migrate():
    """
    Run once at launch. Brings settings over from the app's earlier name and
    moves any API key still sitting in a file into the Keychain.
    """
    if not os.path.exists(CONFIG_FILE) and os.path.isdir(_OLD_DIR):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        for name in ("config.json", "dictionary.txt", "history.jsonl", "last.wav", "fixtures"):
            src, dst = os.path.join(_OLD_DIR, name), os.path.join(CONFIG_DIR, name)
            try:
                if os.path.isdir(src):
                    shutil.copytree(src, dst)
                elif os.path.exists(src):
                    shutil.copy2(src, dst)
            except Exception:
                pass
    with _lock:
        cfg = dict(_load())
        moved = False
        for name in _KEYS:
            if cfg.get(name) and keychain.put(name, cfg[name]):
                _key_cache[name] = cfg.pop(name)
                moved = True
        if moved:
            _save(cfg)


# -- settings --------------------------------------------------------------

def get(name):
    val = _load().get("settings", {}).get(name)
    return DEFAULTS.get(name) if val is None else val


def put(name, value):
    with _lock:
        cfg = dict(_load())
        cfg["settings"] = dict(cfg.get("settings", {}), **{name: value})
        _save(cfg)


# -- dictionary ------------------------------------------------------------

def ensure_dictionary():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(DICT_FILE):
        with open(DICT_FILE, "w") as f:
            f.write(_DICT_TEMPLATE)
    return DICT_FILE


def dictionary():
    """Returns (terms, replacements) - terms is a list, replacements a dict."""
    terms, repl = [], {}
    try:
        with open(ensure_dictionary(), "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=>" in line:
                    wrong, right = [p.strip() for p in line.split("=>", 1)]
                    if wrong and right:
                        repl[wrong] = right
                        if right not in terms:
                            terms.append(right)
                elif line not in terms:
                    terms.append(line)
    except Exception:
        pass
    return terms[:100], repl


# -- history ---------------------------------------------------------------

_HISTORY_MAX = 200


def add_history(text, raw, engine, seconds):
    if not get("history") or not text:
        return
    try:
        rows = read_history()
        rows.append({"t": int(time.time()), "text": text, "raw": raw,
                     "engine": engine, "seconds": round(seconds, 1)})
        rows = rows[-_HISTORY_MAX:]
        tmp = HISTORY_FILE + ".tmp"
        with open(tmp, "w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, HISTORY_FILE)
    except Exception:
        pass


def read_history():
    rows = []
    try:
        with open(HISTORY_FILE, "r") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    except Exception:
        pass
    return rows


def last_text():
    rows = read_history()
    return rows[-1]["text"] if rows else None
