"""
The personal dictionary, shared by the Mac and Windows apps.

It follows Wispr Flow's dictionary exactly:

  * An entry is a word or phrase, written exactly as it should appear.
  * "Correct a misspelling" adds the wrong spelling Dictum keeps producing;
    from then on that wrong spelling is always replaced by the entry.
  * Each field is at most 60 characters, is trimmed, and must contain a
    letter or a number. A word can be in the dictionary only once (ignoring
    case); a plain word that is already there can gain a correction.
  * Corrections match whole words in any capitalisation and write the saved
    spelling. The longest phrase wins when two overlap. "Don -> Dawn" leaves
    "don't" alone, but "John's" still becomes "Bob's".
  * Import takes a .csv: one column is a word, two columns are
    misspelling,word. At most 3 MB and 1,000 new entries; duplicates are
    skipped and counted.
  * Every dictation uses the 200 most recently edited entries.

Stored in dictionary.json in the Dictum folder. The plain dictionary.txt of
earlier versions is brought in once and kept as dictionary.txt.migrated.
"""

import json
import os
import re
import threading
import time

import config

try:
    import unicodedata
except ImportError:                     # never expected; the text is then kept as typed
    unicodedata = None

FILE = os.path.join(config.CONFIG_DIR, "dictionary.json")
_OLD = config.DICT_FILE
MAX_LEN = 60
MAX_IMPORT = 1000
MAX_FILE = 3 * 1024 * 1024
USED_PER_DICTATION = 200

_lock = threading.RLock()
_cache = {"stamp": None, "rows": []}


class Invalid(Exception):
    """A change that cannot be saved; str(e) is shown to the person."""


# -- reading ------------------------------------------------------------------------

def entries():
    """All entries, most recently edited first."""
    _migrate()
    try:
        st = os.stat(FILE)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return []
    with _lock:
        if stamp != _cache["stamp"]:
            try:
                with open(FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                rows = [r for r in data.get("entries", []) if isinstance(r, dict) and r.get("word")]
            except Exception:
                return list(_cache["rows"])          # a half-written file: keep the last good copy
            rows.sort(key=lambda r: (r.get("edited") or 0, r.get("id") or ""), reverse=True)
            _cache["rows"], _cache["stamp"] = rows, stamp
        return [dict(r) for r in _cache["rows"]]


def for_dictation():
    """(words, corrections) for the speech engines and the clean-up: words newest first."""
    rows = entries()[:USED_PER_DICTATION]
    words = []
    fixes = {}
    for r in rows:
        if r["word"] not in words:
            words.append(r["word"])
        if r.get("wrong"):
            fixes[r["wrong"]] = r["word"]
    return words, fixes


# -- validation ---------------------------------------------------------------------

def _clean(value, label):
    value = str(value or "")
    if unicodedata is not None:
        value = unicodedata.normalize("NFC", value)
    value = value.strip()
    value = re.sub(r"\s+", " ", value)
    if not value:
        raise Invalid(f"Enter a {label}.")
    if len(value) > MAX_LEN:
        raise Invalid(f"Keep the {label} to {MAX_LEN} characters.")
    if not any(ch.isalnum() for ch in value):
        raise Invalid(f"The {label} needs at least one letter or number.")
    return value


def _key(value):
    return re.sub(r"\s+", " ", (value or "").strip()).casefold().replace("’", "'")


# -- changing --------------------------------------------------------------------------

def _conflicts(rows, own, word, wrong):
    """Refuse an entry that would fight another one. `own` is the entry being changed, if any."""
    others = [r for r in rows if r is not own]
    hit = next((r for r in others if r.get("wrong") and _key(r["wrong"]) == _key(word)), None)
    if hit is not None:
        raise Invalid(f"Dictum already corrects “{hit['wrong']}” to “{hit['word']}”.")
    if wrong is None:
        return
    hit = next((r for r in others if r.get("wrong") and _key(r["wrong"]) == _key(wrong)), None)
    if hit is not None:
        raise Invalid(f"“{hit['wrong']}” already corrects to “{hit['word']}”.")
    hit = next((r for r in others if _key(r["word"]) == _key(wrong)), None)
    if hit is not None:
        raise Invalid(f"“{hit['word']}” is a word in your dictionary, so it cannot be a misspelling.")


def add(word, wrong=None, source="manual"):
    """Add a word, or a word with its misspelling. Returns the saved entry."""
    word = _clean(word, "word")
    wrong = _clean(wrong, "misspelling") if wrong not in (None, "") else None
    if wrong is not None and wrong == word:
        raise Invalid("The misspelling is the same as the word.")
    with _lock:
        rows = entries()
        same = next((r for r in rows if _key(r["word"]) == _key(word)), None)
        _conflicts(rows, same, word, wrong)
        if same is not None:
            if wrong is None or same.get("wrong"):
                raise Invalid(f"“{same['word']}” is already in your dictionary."
                              + (" Edit it to change its correction." if same.get("wrong") and wrong else ""))
            same.update(word=word, wrong=wrong, edited=_now())    # a plain word gains its correction
            _save(rows)
            return dict(same)
        now = _now()
        row = {"id": _new_id(), "word": word, "added": now, "edited": now, "source": source}
        if wrong is not None:
            row["wrong"] = wrong
        rows.append(row)
        _save(rows)
        return dict(row)


def edit(entry_id, word, wrong=None):
    """Change an entry. Returns (entry, changed)."""
    word = _clean(word, "word")
    wrong = _clean(wrong, "misspelling") if wrong not in (None, "") else None
    if wrong is not None and wrong == word:
        raise Invalid("The misspelling is the same as the word.")
    with _lock:
        rows = entries()
        row = next((r for r in rows if r["id"] == entry_id), None)
        if row is None:
            raise Invalid("That word is no longer in your dictionary.")
        if row["word"] == word and row.get("wrong") == wrong:
            return dict(row), False
        if any(r is not row and _key(r["word"]) == _key(word) for r in rows):
            raise Invalid(f"“{word}” is already in your dictionary.")
        _conflicts(rows, row, word, wrong)
        row["word"] = word
        if wrong is None:
            row.pop("wrong", None)
        else:
            row["wrong"] = wrong
        row["edited"] = _now()
        _save(rows)
        return dict(row), True


def delete(entry_ids):
    """Remove entries for good. Returns how many were removed."""
    ids = set(entry_ids)
    with _lock:
        rows = entries()
        keep = [r for r in rows if r["id"] not in ids]
        if len(keep) != len(rows):
            _save(keep)
        return len(rows) - len(keep)


# -- import ----------------------------------------------------------------------------

def parse_csv(data):
    """
    Read a dictionary .csv (bytes). Returns {"items": [{word, wrong}], "duplicates": n,
    "skipped": n} or raises Invalid with the message to show.
    """
    if len(data) > MAX_FILE:
        raise Invalid("File is too large (max 3MB)")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("cp1252")
        except UnicodeDecodeError:
            raise Invalid("Failed to read file")
    if "\x00" in text:
        raise Invalid("Incorrect file format")
    rows, skipped = [], 0
    for line in text.splitlines():
        if not line.strip():
            continue                                      # blank line
        cells = _csv_line(line)
        if cells is None:
            skipped += 1                                  # an unterminated quote and the like
            continue
        cells = [c.strip() for c in cells]
        while cells and not cells[-1]:
            cells.pop()
        if not cells or not any(cells):
            continue
        if len(cells) > 2 or (len(cells) == 2 and not cells[0]):
            skipped += 1
            continue
        try:
            if len(cells) == 1:
                rows.append({"word": _clean(cells[0], "word"), "wrong": None})
            else:
                wrong, word = _clean(cells[0], "misspelling"), _clean(cells[1], "word")
                if wrong == word:
                    raise Invalid("same")
                rows.append({"word": word, "wrong": wrong})
        except Invalid:
            skipped += 1
    if not rows:
        raise Invalid("No dictionary items found in file")
    existing = entries()
    words = {_key(r["word"]) for r in existing}
    wrongs = {_key(r["wrong"]) for r in existing if r.get("wrong")}
    plain = {_key(r["word"]) for r in existing if not r.get("wrong")}
    items, duplicates, seen = [], 0, set()
    for r in rows:
        k = (_key(r["word"]), _key(r["wrong"]) if r["wrong"] else None)
        if k in seen:
            duplicates += 1                                # a repeat inside the file: keep the first
            continue
        seen.add(k)
        if r["wrong"] and _key(r["wrong"]) in wrongs:
            duplicates += 1
            continue
        if k[0] in words and not (r["wrong"] and k[0] in plain):
            duplicates += 1
            continue
        items.append(r)
    if len(items) > MAX_IMPORT:
        raise Invalid("Cannot import more than 1,000 entries. Please try again.")
    return {"items": items, "duplicates": duplicates, "skipped": skipped}


def _csv_line(line):
    """
    One line of a .csv: cells split on commas, "quoted, values" kept whole and
    "" inside quotes read as one quote. None for a line that cannot be read.
    """
    cells, cur, i, n = [], [], 0, len(line)
    while True:
        while i < n and line[i] in " \t":
            i += 1                                        # spaces before a cell
        if i < n and line[i] == '"':
            i += 1
            while True:
                if i >= n:
                    return None                           # the quote never closes
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        cur.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                cur.append(line[i])
                i += 1
            while i < n and line[i] in " \t":
                i += 1
            if i < n and line[i] != ",":
                return None                               # text after a closing quote
        else:
            while i < n and line[i] != ",":
                cur.append(line[i])
                i += 1
        cells.append("".join(cur))
        cur = []
        if i >= n:
            return cells
        i += 1                                            # the comma


def import_items(items):
    """Add parsed items. Returns how many were added."""
    added = 0
    for r in items:
        try:
            add(r["word"], r.get("wrong"), source="import")
            added += 1
        except Invalid:
            pass
    return added


# -- storage ---------------------------------------------------------------------------

_last = [0.0]


def _now():
    """A time that always moves forward, so 'most recently edited' never ties."""
    t = max(round(time.time(), 3), round(_last[0] + 0.001, 3))
    _last[0] = t
    return t


def _new_id():
    return "w" + format(int(time.time() * 1000), "x") + os.urandom(3).hex()


def _save(rows):
    os.makedirs(config.CONFIG_DIR, exist_ok=True)
    tmp = FILE + ".tmp"
    out = sorted(rows, key=lambda r: r.get("added") or 0)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "entries": out}, f, ensure_ascii=False, indent=1)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, FILE)
    _cache["stamp"] = None


_done = []


def _migrate():
    """Bring in dictionary.txt from earlier versions, once. Readers wait until it is done."""
    if _done:
        return
    with _lock:
        if _done:
            return
        try:
            _migrate_now()
        finally:
            _done.append(True)


def _migrate_now():
    if os.path.exists(FILE) or not os.path.exists(_OLD):
        return
    rows, keys, wrongs = [], set(), set()
    base = time.time() - 1
    try:
        with open(_OLD, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except Exception:
        return
    for n, line in enumerate(lines):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        wrong = None
        if "=>" in line:
            wrong, line = [p.strip() for p in line.split("=>", 1)]
            if not wrong or not line:
                continue                           # 1.0 ignored a half-written replacement too
        try:
            word = _clean(line, "word")
            wrong = _clean(wrong, "misspelling") if wrong else None
        except Invalid:
            continue
        if wrong and (wrong == word or _key(wrong) in wrongs):
            wrong = None
        same = next((r for r in rows if _key(r["word"]) == _key(word)), None)
        if same is not None:
            if wrong and not same.get("wrong"):
                same["wrong"] = wrong
                wrongs.add(_key(wrong))
            continue
        t = round(base + n / 1000.0, 3)            # keep the file's order
        row = {"id": _new_id() + format(n, "x"), "word": word, "added": t, "edited": t, "source": "migrated"}
        if wrong:
            row["wrong"] = wrong
            wrongs.add(_key(wrong))
        rows.append(row)
        keys.add(_key(word))
    _save(rows)
    try:
        os.replace(_OLD, _OLD + ".migrated")
    except OSError:
        pass
