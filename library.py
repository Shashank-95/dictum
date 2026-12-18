"""
Every dictation, kept on this computer: the finished text, what was heard,
and the exact recording that was sent to the speech services.

Layout inside the Dictum folder:

  history/2026-12-18.jsonl      one line per dictation, filed under the local
                                date it was spoken
  audio/2026-12-18/<id>.wav     its recording: 16 kHz, mono, 16-bit, byte for
                                byte what the speech services received

An id is "YYYYMMDD-HHMMSSmmm-xxxxxx": it sorts by time and names its own day,
so any entry is found without searching. The text of a dictation is kept
until the person deletes it; recordings are kept for the period chosen in
Settings (30 days unless changed).

Both the app and, on Windows, the separate Home window process write here,
so every change takes a lock file and rewrites a day atomically.
"""

import datetime
import json
import os
import re
import shutil
import sys
import threading
import time

import config

HISTORY_DIR = os.path.join(config.CONFIG_DIR, "history")
AUDIO_DIR = os.path.join(config.CONFIG_DIR, "audio")
_LOCK_FILE = os.path.join(config.CONFIG_DIR, "library.lock")
_OLD_FILE = config.HISTORY_FILE                   # history.jsonl, before 1.1
_DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})\.jsonl$")
_ID = re.compile(r"^(\d{8})-\d{9}-[0-9a-f]{6}$")
_thread_lock = threading.RLock()

KEEP_AUDIO_CHOICES = (7, 30, 90, 365, 0)          # days; 0 keeps recordings forever


# -- locking ----------------------------------------------------------------------------

class _Locked:
    """Holds the library lock across threads and processes."""

    def __enter__(self):
        _thread_lock.acquire()
        os.makedirs(config.CONFIG_DIR, exist_ok=True)
        self._f = open(_LOCK_FILE, "a+")
        try:
            if sys.platform == "win32":
                import msvcrt
                self._f.seek(0)
                while True:
                    try:
                        msvcrt.locking(self._f.fileno(), msvcrt.LK_LOCK, 1)
                        break
                    except OSError:
                        time.sleep(0.05)
            else:
                import fcntl
                fcntl.flock(self._f, fcntl.LOCK_EX)
        except Exception:
            self._f.close()
            _thread_lock.release()
            raise
        return self

    def __exit__(self, *exc):
        try:
            if sys.platform == "win32":
                import msvcrt
                self._f.seek(0)
                msvcrt.locking(self._f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._f, fcntl.LOCK_UN)
        finally:
            self._f.close()
            _thread_lock.release()


# -- ids, days and paths -------------------------------------------------------------------

_issued = {"stem": None, "ids": set()}


def new_id(when=None):
    """A new id. Never the same twice in this process, even within one millisecond."""
    when = time.time() if when is None else when
    lt = time.localtime(when)
    ms = int((when % 1) * 1000)
    stem = time.strftime("%Y%m%d-%H%M%S", lt) + f"{ms:03d}-"
    with _thread_lock:
        if _issued["stem"] != stem:
            _issued["stem"], _issued["ids"] = stem, set()
        while True:
            eid = stem + os.urandom(3).hex()
            if eid not in _issued["ids"]:
                _issued["ids"].add(eid)
                return eid


def day_of(entry_id):
    """'20261218-...' -> '2026-12-18', or None for a malformed id."""
    if not isinstance(entry_id, str) or not _ID.match(entry_id):
        return None
    d = entry_id[:8]
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def _day_file(day):
    return os.path.join(HISTORY_DIR, day + ".jsonl")


def audio_path(entry_id):
    day = day_of(entry_id)
    return os.path.join(AUDIO_DIR, day, entry_id + ".wav") if day else None


def _valid_day(day):
    try:
        datetime.date.fromisoformat(day)
        return True
    except Exception:
        return False


# -- reading -------------------------------------------------------------------------------

_count_cache = {}


def days():
    """[(day, count)] newest first, for every day that has at least one dictation."""
    migrate()
    out = []
    try:
        names = os.listdir(HISTORY_DIR)
    except OSError:
        return out
    for name in names:
        if not _DAY.match(name):
            continue
        day = name[:-6]
        if not _valid_day(day):
            continue
        path = os.path.join(HISTORY_DIR, name)
        try:
            st = os.stat(path)
        except OSError:
            continue
        stamp = (st.st_mtime_ns, st.st_size)
        hit = _count_cache.get(day)
        if hit and hit[0] == stamp:
            n = hit[1]
        else:
            n = len(_read_day(day))
            _count_cache[day] = (stamp, n)
        if n:
            out.append((day, n))
    out.sort(reverse=True)
    return out


def _read_day(day):
    rows = []
    try:
        with open(_day_file(day), "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue                      # a torn line never hides the rest
                if isinstance(row, dict) and day_of(row.get("id")) == day:
                    rows.append(row)
    except OSError:
        pass
    seen, unique = set(), []
    for row in reversed(rows):                    # the last write of an id wins
        if row["id"] not in seen:
            seen.add(row["id"])
            unique.append(row)
    unique.sort(key=lambda r: r["id"])
    return unique


def entries(day):
    """The dictations of one day, oldest first, each with 'audio': True when its recording is kept."""
    if not _valid_day(day or ""):
        return []
    rows = _read_day(day)
    for r in rows:
        p = audio_path(r["id"])
        r["audio"] = bool(p and os.path.exists(p))
    return rows


def get(entry_id):
    day = day_of(entry_id)
    if not day:
        return None
    for r in entries(day):
        if r["id"] == entry_id:
            return r
    return None


def latest():
    """The newest dictation, or None."""
    for day, _n in days():
        rows = entries(day)
        if rows:
            return rows[-1]
    return None


def last_text():
    """The newest finished text (failed dictations have none)."""
    for day, _n in days():
        for r in reversed(entries(day)):
            if r.get("status", "ok") == "ok" and r.get("text"):
                return r["text"]
    return None


def search(query, day=None, limit=300):
    """
    Dictations whose text or heard words contain every word of the query,
    ignoring case, with curly and straight apostrophes alike. Newest first. Returns (rows, more).
    """
    words = [w for w in _fold(query).split() if w]
    if not words:
        return [], False
    pool = [day] if day else [d for d, _n in days()]
    out = []
    for d in pool:
        for r in reversed(entries(d)):
            hay = _fold((r.get("text") or "") + " \n " + (r.get("raw") or ""))
            if all(w in hay for w in words):
                out.append(r)
                if len(out) > limit:
                    return out[:limit], True
    return out, False


def _fold(s):
    return (s or "").lower().replace("’", "'").replace("‘", "'")


def stats():
    """Counts for the History header: today, this week (from Monday) and all time."""
    today = datetime.date.today()
    monday = today - datetime.timedelta(days=today.weekday())
    out = {"today_words": 0, "week_words": 0, "total_words": 0, "total": 0}
    for day, _n in days():
        d = datetime.date.fromisoformat(day)
        for r in _read_day(day):
            if r.get("status", "ok") != "ok":
                continue
            n = len((r.get("text") or "").split())
            out["total_words"] += n
            out["total"] += 1
            if d >= monday:
                out["week_words"] += n
            if d == today:
                out["today_words"] += n
    return out


def stamp():
    """Changes whenever anything in the library changes; cheap to poll."""
    parts = []
    for path in (HISTORY_DIR, AUDIO_DIR):
        try:
            parts.append(os.stat(path).st_mtime_ns)
        except OSError:
            parts.append(0)
    try:
        for name in os.listdir(HISTORY_DIR):
            if name.endswith(".jsonl"):
                st = os.stat(os.path.join(HISTORY_DIR, name))
                parts.append(st.st_mtime_ns + st.st_size)
    except OSError:
        pass
    return hash(tuple(parts))


# -- writing ---------------------------------------------------------------------------------

def save_audio(entry_id, wav_bytes):
    """Keep a recording before it is transcribed, so nothing is lost if anything fails."""
    path = audio_path(entry_id)
    if not path or not config.get("history"):
        return False
    with _Locked():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(wav_bytes)
        _private(tmp)
        os.replace(tmp, path)
    return True


def add(entry):
    """Store a finished or failed dictation. entry needs 'id'; returns False when history is off."""
    if not config.get("history"):
        return False
    day = day_of(entry.get("id"))
    if not day:
        raise ValueError("bad id")
    row = {k: v for k, v in entry.items() if k != "audio"}
    with _Locked():
        os.makedirs(HISTORY_DIR, exist_ok=True)
        path = _day_file(day)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        _private(path)
    return True


def update(entry_id, **fields):
    """Change stored fields of one dictation (a retry fills in its text). Returns the new row."""
    day = day_of(entry_id)
    if not day:
        return None
    with _Locked():
        rows = _read_day(day)
        hit = None
        for r in rows:
            if r["id"] == entry_id:
                r.update({k: v for k, v in fields.items() if k != "audio"})
                hit = r
        if hit is None:
            return None
        _write_day(day, rows)
    return hit


def delete(entry_ids):
    """Delete dictations and their recordings for good. Returns how many were removed."""
    by_day = {}
    for i in entry_ids:
        d = day_of(i)
        if d:
            by_day.setdefault(d, set()).add(i)
    removed = 0
    with _Locked():
        for day, ids in by_day.items():
            rows = _read_day(day)
            keep = [r for r in rows if r["id"] not in ids]
            removed += len(rows) - len(keep)
            _write_day(day, keep)
            for i in ids:
                _remove(audio_path(i))
            _prune_dir(os.path.join(AUDIO_DIR, day))
    return removed


def delete_all():
    """Every dictation and recording, gone. The folders are made again on the next dictation."""
    with _Locked():
        for path in (HISTORY_DIR, AUDIO_DIR):
            shutil.rmtree(path, ignore_errors=True)
        _remove(config.LAST_AUDIO)
        _count_cache.clear()


def _write_day(day, rows):
    path = _day_file(day)
    if not rows:
        _remove(path)
        _count_cache.pop(day, None)
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: v for k, v in r.items() if k != "audio"}, ensure_ascii=False) + "\n")
    _private(tmp)
    os.replace(tmp, path)


def _remove(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _prune_dir(path):
    try:
        if os.path.isdir(path) and not os.listdir(path):
            os.rmdir(path)
    except OSError:
        pass


def _private(path):
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


# -- housekeeping --------------------------------------------------------------------------------

def keep_audio_days():
    v = config.get("keep_audio_days")
    return v if v in KEEP_AUDIO_CHOICES else 30


def purge(now=None):
    """
    Remove recordings older than the chosen period, and recordings left
    without a dictation (the app was closed mid-transcription) after a day.
    Returns the number of files removed.
    """
    now = time.time() if now is None else now
    keep = keep_audio_days()
    today = datetime.date.fromtimestamp(now)
    removed = 0
    try:
        folders = os.listdir(AUDIO_DIR)
    except OSError:
        return 0
    with _Locked():
        for folder in folders:
            path = os.path.join(AUDIO_DIR, folder)
            if not (os.path.isdir(path) and _valid_day(folder)):
                continue
            age = (today - datetime.date.fromisoformat(folder)).days
            if keep and age >= keep:
                removed += len(os.listdir(path))
                shutil.rmtree(path, ignore_errors=True)
                continue
            if age < 1:
                continue
            known = {r["id"] for r in _read_day(folder)}
            for name in os.listdir(path):
                stem = name[:-4] if name.endswith(".wav") else name
                if name.endswith(".tmp") or stem not in known:
                    _remove(os.path.join(path, name))
                    removed += 1
            _prune_dir(path)
    return removed


def audio_bytes():
    """Space the kept recordings take, in bytes."""
    total = 0
    for root, _dirs, files in os.walk(AUDIO_DIR):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


_migrated = []


def migrate():
    """Bring the single history file of earlier versions into the library, once."""
    if _migrated:
        return
    with _thread_lock:
        if _migrated:
            return
        try:
            _migrate_now()
        finally:
            _migrated.append(True)


def _migrate_now():
    if not os.path.exists(_OLD_FILE):
        return
    try:
        rows = []
        with open(_OLD_FILE, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
        with _Locked():
            os.makedirs(HISTORY_DIR, exist_ok=True)
            by_day = {}
            for r in rows:
                if not isinstance(r, dict) or not r.get("text"):
                    continue
                t = float(r.get("t") or 0)
                i = new_id(t)
                row = {"id": i, "t": t, "text": r["text"], "raw": r.get("raw") or "",
                       "engine": r.get("engine") or "", "seconds": r.get("seconds") or 0,
                       "app": "", "status": "ok"}
                by_day.setdefault(day_of(i), []).append(row)
            for day, new in by_day.items():
                merged = {x["id"]: x for x in _read_day(day)}
                for x in new:
                    merged[x["id"]] = x
                _write_day(day, sorted(merged.values(), key=lambda x: x["id"]))
        os.replace(_OLD_FILE, _OLD_FILE + ".migrated")
    except Exception as e:
        print(f"history migration failed: {e}", flush=True)
