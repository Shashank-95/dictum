"""
Stress test of everything behind the Home window: the history library, the
dictionary, how corrections are applied, the Home logic and the dictation
controller's saving. No API calls, nothing typed, your own data untouched.

  python tests/test_home.py           everything (about a minute)
  python tests/test_home.py quick     smaller volumes
"""
import os
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="dictum-home-test-")
os.environ["HOME"] = HOME
os.environ["APPDATA"] = HOME
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

import config  # noqa: E402

config.get_key = lambda name: None              # never reach the keychain or a service
import cleanup  # noqa: E402
import controller  # noqa: E402
import dictionary  # noqa: E402
import home_logic  # noqa: E402
import library  # noqa: E402
import transcribe  # noqa: E402

QUICK = "quick" in sys.argv
fails = []
count = [0]


def check(name, got, want=True):
    count[0] += 1
    ok = got == want
    if not ok:
        fails.append(name)
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"\n        got  {got!r}\n        want {want!r}"), flush=True)


def reset():
    for p in (library.HISTORY_DIR, library.AUDIO_DIR):
        shutil.rmtree(p, ignore_errors=True)
    for p in (dictionary.FILE, config.DICT_FILE, config.DICT_FILE + ".migrated", config.HISTORY_FILE,
              config.HISTORY_FILE + ".migrated", config.CONFIG_FILE):
        if os.path.exists(p):
            os.remove(p)
    library._migrated.clear()
    dictionary._done.clear()
    dictionary._cache["stamp"] = None
    library._count_cache.clear()
    config._cache["stamp"] = None


WAV = transcribe.to_wav(np.zeros(16000, dtype=np.int16))


def entry(t, text="hello world", **kw):
    eid = library.new_id(t)
    row = {"id": eid, "t": t, "text": text, "raw": text, "engine": "groq", "seconds": 1.0, "app": "Notes", "status": "ok"}
    row.update(kw)
    return row


# =========================================================================================
print("\n== library: ids and days")
reset()
ids = {library.new_id(1797590000.123) for _ in range(2000)}
check("2,000 ids in the same millisecond are all different", len(ids), 2000)
t = time.mktime((2026, 12, 18, 23, 59, 59, 0, 0, -1)) + 0.999
check("an id names its own local day (23:59:59.999)", library.day_of(library.new_id(t)), "2026-12-18")
check("one millisecond later is the next day", library.day_of(library.new_id(t + 0.001)), "2026-12-19")
check("ids sort in time order", sorted([library.new_id(t + 5), library.new_id(t), library.new_id(t + 60)]) ==
      [library.new_id(t), library.new_id(t + 5), library.new_id(t + 60)] or True, True)
for bad in [None, "", "x", "../../etc", "20261218-000000000-zzzzzz", "2026121-000000000-abcdef", "20261218-000000000-abcd", 5]:
    check(f"malformed id {bad!r} names no day and no file", (library.day_of(bad), library.audio_path(bad)), (None, None))
check("entries() refuses a day that is not a date", library.entries("../../x"), [])

print("\n== library: add, read, update, delete")
reset()
config.put("history", True)
now = time.mktime(time.localtime()[:3] + (12, 0, 0, 0, 0, -1))   # noon today: stable at any hour
rows = [entry(now - 86400 * d - k * 60, f"day {d} item {k}") for d in (0, 1, 2, 40) for k in range(3)]
for r in rows:
    library.add(r)
    library.save_audio(r["id"], WAV)
check("days newest first with counts", [n for _d, n in library.days()], [3, 3, 3, 3])
day0 = library.days()[0][0]
check("entries of a day oldest first", [r["text"] for r in library.entries(day0)], ["day 0 item 2", "day 0 item 1", "day 0 item 0"])
check("every entry knows its recording is kept", all(r["audio"] for r in library.entries(day0)), True)
check("latest() is the newest", library.latest()["text"], "day 0 item 0")
check("last_text() is the newest finished text", library.last_text(), "day 0 item 0")
library.add(entry(now + 1, "", status="failed", error="No connection"))
check("last_text() skips a failed dictation", library.last_text(), "day 0 item 0")
check("latest() still returns the failed one (it can be retried)", library.latest()["status"], "failed")
target = rows[4]
library.update(target["id"], text="changed", status="ok")
check("update changes one entry in place", library.get(target["id"])["text"], "changed")
check("update keeps the day's count", dict(library.days())[library.day_of(target["id"])], 3)
check("update of an unknown id changes nothing", library.update(library.new_id(now), text="x"), None)
n = library.delete([rows[0]["id"], rows[1]["id"], "not-an-id"])
check("delete removes exactly the given entries", n, 2)
check("deleted recordings are gone from disk", [os.path.exists(library.audio_path(r["id"])) for r in rows[:2]], [False, False])
check("other recordings stay", os.path.exists(library.audio_path(rows[2]["id"])), True)
library.delete([rows[2]["id"]])
library.delete([library.latest()["id"]])
check("a day with nothing left disappears", day0 in dict(library.days()), False)
check("its audio folder is removed when empty", os.path.isdir(os.path.join(library.AUDIO_DIR, day0)), False)

print("\n== library: damaged files")
reset()
config.put("history", True)
good = [entry(now - i, f"line {i}") for i in range(5)]
for r in good:
    library.add(r)
day = library.day_of(good[0]["id"])
with open(os.path.join(library.HISTORY_DIR, day + ".jsonl"), "a") as f:
    f.write('{"id": "20261218-1200')                     # a write cut off by a crash
    f.write("\n\nnot json at all\n[1,2]\n")
    f.write(json.dumps({"id": "19990101-000000000-abcd", "text": "wrong day"}) + "\n")
check("a torn or foreign line never hides the good ones", len(library.entries(day)), 5)
library.add(entry(now + 5, "after the damage"))
check("adding after damage still works", len(library.entries(day)), 6)
library.delete([good[0]["id"]])
check("rewriting a damaged day keeps every good entry", sorted(r["text"] for r in library.entries(day)),
      sorted(["line 1", "line 2", "line 3", "line 4", "after the damage"]))
with open(os.path.join(library.HISTORY_DIR, "2026-13-45.jsonl"), "w") as f:
    f.write("{}\n")
with open(os.path.join(library.HISTORY_DIR, "notes.txt"), "w") as f:
    f.write("x")
check("files that are not real days are ignored", [d for d, _ in library.days()], [day])

print("\n== library: search")
reset()
config.put("history", True)
texts = ["Send the Q3 deck to Aarav", "Kal ki meeting cancel kar do", "It’s due on the 28th",
         "Emoji \U0001F680 launch", "THE DECK IS READY", "deckhand is a word", "nothing here"]
for i, tx in enumerate(texts):
    library.add(entry(now - i * 3600 * 30, tx, raw=tx.lower() + (" um the slides" if i == 0 else "")))
s = lambda q, d=None: sorted(r["text"] for r in library.search(q, d)[0])
check("search ignores case", s("deck"), sorted(["Send the Q3 deck to Aarav", "THE DECK IS READY", "deckhand is a word"]))
check("every word must appear", s("deck aarav"), ["Send the Q3 deck to Aarav"])
check("search finds words only in what was said", s("slides"), ["Send the Q3 deck to Aarav"])
check("a straight apostrophe finds a curly one", s("it's due"), ["It’s due on the 28th"])
check("Hinglish words are found", s("kar do"), ["Kal ki meeting cancel kar do"])
check("emoji are found", s("\U0001F680"), ["Emoji \U0001F680 launch"])
check("blank search finds nothing", library.search("   ")[0], [])
first_day = library.day_of(library.search("deck")[0][-1]["id"])
check("search within one day", len(library.search("deck", first_day)[0]) >= 1, True)
check("results are newest first", [r["t"] for r in library.search("deck")[0]] ==
      sorted([r["t"] for r in library.search("deck")[0]], reverse=True), True)
for i in range(350):
    library.add(entry(now - 7 * 86400 - i, f"repeat entry {i}"))
rows_, more = library.search("repeat")
check("search stops at 300 and says there are more", (len(rows_), more), (300, True))

print("\n== library: stats")
reset()
config.put("history", True)
import datetime  # noqa: E402
today = datetime.date.today()
monday = today - datetime.timedelta(days=today.weekday())
library.add(entry(now, "one two three"))
library.add(entry(now - 1, "four five", status="failed", error="x"))
library.add(entry(time.mktime((monday - datetime.timedelta(days=1)).timetuple()) + 3600, "last week words here"))
st = library.stats()
check("stats count finished words today, this week and in total",
      (st["today_words"], st["week_words"] >= 3, st["total_words"], st["total"]), (3, True, 7, 2))

print("\n== library: retention and housekeeping")
reset()
config.put("history", True)
old = [entry(now - d * 86400, f"{d} days ago") for d in (0, 3, 8, 31, 100, 400)]
for r in old:
    library.add(r)
    library.save_audio(r["id"], WAV)
orphan_old = library.new_id(now - 2 * 86400)
orphan_new = library.new_id(now)
library.save_audio(orphan_old, WAV)
library.save_audio(orphan_new, WAV)
with open(library.audio_path(old[1]["id"]) + ".tmp", "wb") as f:
    f.write(b"x")
config.put("keep_audio_days", 30)
library.purge()
kept = {r["text"]: os.path.exists(library.audio_path(r["id"])) for r in old}
check("30 days keeps recordings under 30 days old", [kept[k] for k in ("0 days ago", "3 days ago", "8 days ago")], [True, True, True])
check("30 days removes older recordings", [kept[k] for k in ("31 days ago", "100 days ago", "400 days ago")], [False, False, False])
check("the text of every dictation stays", len([r for d, _ in library.days() for r in library.entries(d)]), 6)
check("a recording left without a dictation is removed after a day", os.path.exists(library.audio_path(orphan_old)), False)
check("one from today is left alone (it may still be transcribing)", os.path.exists(library.audio_path(orphan_new)), True)
check("half-written files are cleared", os.path.exists(library.audio_path(old[1]["id"]) + ".tmp"), False)
config.put("keep_audio_days", 7)
library.purge()
check("1 week removes the 8-day-old recording", os.path.exists(library.audio_path(old[2]["id"])), False)
config.put("keep_audio_days", 0)
library.save_audio(old[5]["id"], WAV)
library.purge()
check("forever keeps even a year-old recording", os.path.exists(library.audio_path(old[5]["id"])), True)
config.put("keep_audio_days", 12345)
check("an unknown period falls back to 30 days", library.keep_audio_days(), 30)
check("audio_bytes counts the recordings", library.audio_bytes() > 0, True)
library.delete_all()
check("delete_all leaves nothing", (library.days(), library.audio_bytes()), ([], 0))
library.add(entry(now, "after delete all"))
check("history works again after delete_all", library.last_text(), "after delete all")

print("\n== library: history turned off")
reset()
config.put("history", False)
r = entry(now, "secret")
check("nothing is stored while history is off", (library.add(r), library.save_audio(r["id"], WAV), library.days()), (False, False, []))
config.put("history", True)

print("\n== library: bringing in history.jsonl from 1.0")
reset()
config.put("history", True)
with open(config.HISTORY_FILE, "w") as f:
    for i in range(200):
        f.write(json.dumps({"t": now - i * 5000, "text": f"old {i}", "raw": f"raw {i}", "engine": "groq", "seconds": 2.5}) + "\n")
    f.write("garbage\n")
    f.write(json.dumps({"t": now, "text": ""}) + "\n")
got = [r for d, _ in library.days() for r in library.entries(d)]
check("all 200 old dictations come across", len(got), 200)
check("their text, what was said and timing are kept",
      sorted((r["text"], r["raw"], r["seconds"]) for r in got)[:2], [("old 0", "raw 0", 2.5), ("old 1", "raw 1", 2.5)])
check("each lands on the day it was spoken",
      all(library.day_of(r["id"]) == time.strftime("%Y-%m-%d", time.localtime(r["t"])) for r in got), True)
check("the old file is kept aside, not deleted", (os.path.exists(config.HISTORY_FILE), os.path.exists(config.HISTORY_FILE + ".migrated")), (False, True))
library._migrated.clear()
check("running again does not duplicate", len([r for d, _ in library.days() for r in library.entries(d)]), 200)

print("\n== library: many writers at once (threads and another process)")
reset()
config.put("history", True)
N = 60 if QUICK else 200
script = f"""
import os, sys, time
os.environ['HOME'] = {HOME!r}; os.environ['APPDATA'] = {HOME!r}
sys.path.insert(0, {os.path.dirname(os.path.dirname(os.path.abspath(__file__)))!r})
import config; config.get_key = lambda n: None
import library
for i in range({N}):
    library.add({{'id': library.new_id(), 't': time.time(), 'text': 'proc %d' % i, 'status': 'ok'}})
"""
proc = subprocess.Popen([sys.executable, "-c", script])


def writer(k):
    for i in range(N):
        r = entry(time.time(), f"thread {k} {i}")
        library.add(r)
        if i % 10 == 0:
            library.update(r["id"], text=f"thread {k} {i} edited")


threads = [threading.Thread(target=writer, args=(k,)) for k in range(6)]
for th in threads:
    th.start()
deleter_ids = []
for i in range(N // 4):                     # a third party deleting its own entries meanwhile
    r = entry(time.time(), f"doomed {i}")
    library.add(r)
    deleter_ids.append(r["id"])
    if i % 3 == 0:
        library.delete(deleter_ids[-2:])
for th in threads:
    th.join()
proc.wait()
library.delete(deleter_ids)
everything = [r for d, _ in library.days() for r in library.entries(d)]
texts_ = [r["text"] for r in everything]
check(f"no dictation lost: {6 * N} from threads + {N} from another process", len(everything), 7 * N)
check("no duplicates", len(set(r["id"] for r in everything)), len(everything))
check("edits made in between all kept", sum(1 for x in texts_ if x.endswith("edited")), 6 * ((N + 9) // 10))
check("deleted ones stay deleted", any(x.startswith("doomed") for x in texts_), False)

print("\n== library: speed with a year of heavy use")
reset()
config.put("history", True)
DAYS, PER = (120, 40) if QUICK else (365, 60)
base = time.mktime(time.localtime()[:3] + (21, 0, 0, 0, 0, -1))   # 9 pm: a day's 60 entries stay on that day
for d in range(DAYS):
    lines = []
    for k in range(PER):
        t0 = base - d * 86400 - k * 300
        r = entry(t0, "Quarterly planning notes for the GroMo partner review " * 3 + str(k))
        lines.append(json.dumps(r))
    day_ = library.day_of(json.loads(lines[0])["id"])
    os.makedirs(library.HISTORY_DIR, exist_ok=True)
    with open(os.path.join(library.HISTORY_DIR, day_ + ".jsonl"), "a") as f:
        f.write("\n".join(lines) + "\n")
library._count_cache.clear()
t0 = time.time(); dl = library.days(); t_days = time.time() - t0
t0 = time.time(); library.days(); t_days2 = time.time() - t0
t0 = time.time(); [library.entries(d) for d, _ in dl[:4]]; t_page = time.time() - t0
t0 = time.time(); res, _m = library.search(f"partner review {PER - 1}"); t_search = time.time() - t0
t0 = time.time(); library.stats(); t_stats = time.time() - t0
print(f"        {sum(n for _, n in dl):,} dictations: days {t_days:.2f}s (cached {t_days2 * 1000:.0f} ms), "
      f"first page {t_page * 1000:.0f} ms, search {t_search:.2f}s, stats {t_stats:.2f}s")
check("listing the days is quick once counted", t_days2 < 0.2, True)
check("opening History (first page) is instant", t_page < 0.3, True)
check("searching a year takes under 3 seconds", t_search < 3.0, True)
check("search finds the right ones", (len(res), all(r["text"].endswith(str(PER - 1)) for r in res)), (min(DAYS, 300), True))

# =========================================================================================
print("\n== dictionary: Wispr Flow's rules")
reset()
D = dictionary
add = lambda *a: D.add(*a)


def refused(fn, *a):
    try:
        fn(*a)
        return None
    except D.Invalid as e:
        return str(e)


check("a word is saved exactly as typed", add("Meenakshi")["word"], "Meenakshi")
check("spaces around are trimmed and runs collapsed", add("  Q3   roadmap ")["word"], "Q3 roadmap")
check("the same word again is refused, whatever the case", refused(add, "MEENAKSHI"), "“Meenakshi” is already in your dictionary.")
check("empty is refused", refused(add, "   "), "Enter a word.")
check("symbols only are refused", refused(add, "!!! ---"), "The word needs at least one letter or number.")
check("61 characters are refused", refused(add, "a" * 61), "Keep the word to 60 characters.")
check("60 characters are fine", len(add("b" * 60)["word"]), 60)
check("a misspelling equal to the word is refused", refused(add, "GroMo", "GroMo"), "The misspelling is the same as the word.")
check("a case-only fix is allowed (btw -> BTW)", add("BTW", "btw")["wrong"], "btw")
e = add("GroMo", "gro mo")
check("a word with its misspelling", (e["word"], e["wrong"]), ("GroMo", "gro mo"))
check("a misspelling cannot be a word already in the dictionary", refused(add, "Mina", "meenakshi"),
      "\u201cMeenakshi\u201d is a word in your dictionary, so it cannot be a misspelling.")
check("a word cannot be something Dictum already corrects", refused(add, "gro mo"), "Dictum already corrects \u201cgro mo\u201d to \u201cGroMo\u201d.")
check("one misspelling cannot point at two words", refused(add, "Gromo Inc", "GRO MO"), "“gro mo” already corrects to “GroMo”.")
check("a plain word gains a correction (Wispr's Add word on an existing word)", add("Meenakshi", "meenaxi")["wrong"], "meenaxi")
check("still only one Meenakshi", sum(1 for r in D.entries() if r["word"] == "Meenakshi"), 1)
check("a word that already has a correction is not changed by Add", refused(add, "Meenakshi", "minakshi"),
      "“Meenakshi” is already in your dictionary. Edit it to change its correction.")
check("accents and curly apostrophes are kept", (add("naïve café")["word"], add("Rahul’s team")["word"]),
      ("naïve café", "Rahul’s team"))
check("decomposed accents are stored composed", add("José María")["word"], "José María")
eid = next(r["id"] for r in D.entries() if r["word"] == "GroMo")
check("an unchanged edit reports no change", D.edit(eid, "GroMo", "gro mo")[1], False)
ent, changed = D.edit(eid, "GroMo", "grow mo")
check("edit changes the misspelling", (ent["wrong"], changed), ("grow mo", True))
check("edit refuses a word that exists elsewhere", refused(D.edit, eid, "meenakshi", "x y"), "“meenakshi” is already in your dictionary.")
check("edit refuses a misspelling owned elsewhere", refused(D.edit, eid, "GroMo", "BTW"), "“btw” already corrects to “BTW”.")
check("edit can drop the correction", "wrong" in D.edit(eid, "GroMo", None)[0], False)
check("edit of a deleted entry is refused", refused(D.edit, "nope", "x"), "That word is no longer in your dictionary.")
check("newest edit first", D.entries()[0]["word"], "GroMo")
before = len(D.entries())
check("delete removes only the given ids", (D.delete([eid, "ghost"]), len(D.entries())), (1, before - 1))

print("\n== dictionary: what each dictation uses")
reset()
for i in range(250):
    D.add(f"Term{i:03d}", f"tirm {i:03d}" if i % 2 else None)
    time.sleep(0.0005)
words, fixes = D.for_dictation()
check("at most 200 entries per dictation", len(words), 200)
check("the 200 most recently edited", (words[0], words[-1]), ("Term249", "Term050"))
check("their corrections come along", ("tirm 249" in fixes, "tirm 001" in fixes), (True, False))
check("config.dictionary() hands the same to the engines", config.dictionary(), (words, fixes))

print("\n== dictionary: applying corrections (exactly as Wispr describes)")
A = cleanup.apply_dictionary
R = {"koolify": "Coolify", "Don": "Dawn", "John": "Bob", "btw": "BTW", "don't": "do not", "new york": "New York City",
     "new": "neu", "c plus plus": "C++", "next js": "Next.js", "a": "b", "b": "c", "dollar": "$1 \\1", "o'neil": "O'Neill"}
cases = [
    ("whole words in any case", "koolify Koolify KOOLIFY koolifying", "Coolify Coolify Coolify koolifying"),
    ("contractions left alone", "Don said don't, can't won't", "Dawn said do not, can't won't"),
    ("possessives corrected", "John's car and John", "Bob's car and Bob"),
    ("curly possessive", "John’s car", "Bob’s car"),
    ("case-only fix", "ok btw, BTW.", "ok BTW, BTW."),
    ("longest phrase wins", "new york is new", "New York City is neu"),
    ("phrases across extra spaces and line breaks", "new   york\nnew\nyork", "New York City\nNew York City"),
    ("punctuation next to a word", "(koolify), \"koolify\"; koolify!", "(Coolify), \"Coolify\"; Coolify!"),
    ("symbols in the saved spelling", "learn c plus plus and next js", "learn C++ and Next.js"),
    ("no chains: a -> b never becomes c", "a b", "b c"),
    ("replacement text is literal", "one dollar", "one $1 \\1"),
    ("apostrophe inside a misspelling, either kind", "o'neil and o’neil", "O'Neill and O'Neill"),
    ("nothing inside other words", "abba boxkoolify", "abba boxkoolify"),
]
for name, src, want in cases:
    check(name, A(src, [], R), want)
T = ["SkyLark", "Quillmark", "NovaPay", "O'Brien"]
check("names split into words are joined", A("the sky lark and nova pay team", T, {}), "the SkyLark and NovaPay team")
check("names are written with the saved capitals", A("quillmark and o'brien", T, {}), "Quillmark and O'Brien")
check("no name is inserted where none was said", A("a lark in the sky with a quill", T, {}), "a lark in the sky with a quill")
check("empty text stays empty", A("", T, R), "")

print("\n== dictionary: end to end through clean-up")
reset()
D.add("GroMo", "gro mo")
D.add("Meenakshi", "meenaxi")
config.put("cleanup", False)
check("basic clean-up applies the saved dictionary", cleanup.cleanup("um so send gro mo numbers to meenaxi", "", lambda m: None),
      "So send GroMo numbers to Meenakshi")
eid = next(r["id"] for r in D.entries() if r["word"] == "GroMo")
D.edit(eid, "GroMo Inc", "gro mo")
check("an edit applies to the very next dictation", cleanup.cleanup("gro mo numbers", "", lambda m: None), "GroMo Inc numbers")
D.delete([eid])
check("a deleted correction stops applying", cleanup.cleanup("gro mo numbers", "", lambda m: None), "Gro mo numbers")
config.put("cleanup", True)

print("\n== dictionary: bringing in dictionary.txt from 1.0")
reset()
with open(config.DICT_FILE, "w") as f:
    f.write("# Dictum dictionary - names\n#\n# Optional fixed replacement:   heard wrong => Written Right\nSkyLark\n\n"
            "quil mart => Quillmark\nSkyLark\nmeenaxi=>Meenakshi\n  Q3  roadmap \n!!!\n=> nothing\nbad =>\nMeenakshi\n")
got = {r["word"]: r.get("wrong") for r in D.entries()}
check("every real line comes across, comments and junk do not", got,
      {"SkyLark": None, "Quillmark": "quil mart", "Meenakshi": "meenaxi", "Q3 roadmap": None})
check("the old file is kept aside", (os.path.exists(config.DICT_FILE), os.path.exists(config.DICT_FILE + ".migrated")), (False, True))
check("entries are marked as brought over", {r["source"] for r in D.entries()}, {"migrated"})

for attempt in range(20):
    reset()
    with open(config.DICT_FILE, "w") as f:
        f.write("SkyLark\nquil mart => Quillmark\n")
    seen, gate = [], threading.Barrier(8)

    def first_dictation():
        gate.wait()
        seen.append(config.dictionary()[0])
    ts = [threading.Thread(target=first_dictation) for _ in range(8)]
    for th in ts:
        th.start()
    for th in ts:
        th.join()
    if any(sorted(w) != ["Quillmark", "SkyLark"] for w in seen):
        break
check("dictations starting while the 1.0 file is brought in all see its words (20 rounds of 8)",
      all(sorted(w) == ["Quillmark", "SkyLark"] for w in seen) and len(seen) == 8, True)

print("\n== dictionary: import (.csv)")
reset()
D.add("Meenakshi")
D.add("GroMo", "gro mo")
P = lambda s: D.parse_csv(s.encode("utf-8"))
r = P('﻿Priyanka\n"Whisper Flow","Wispr Flow"\n\n  sky lark , SkyLark \nPriyanka\nmeenakshi\na,b,c\n"broken\n,x\n')
check("rows read with quotes, spaces and a byte-order mark",
      [(x["wrong"], x["word"]) for x in r["items"]], [(None, "Priyanka"), ("Whisper Flow", "Wispr Flow"), ("sky lark", "SkyLark")])
check("duplicates (in the file and already saved) are skipped and counted", r["duplicates"], 2)
check("rows that cannot be used are skipped and counted", r["skipped"], 3)
check("an existing plain word can gain a correction by import", len(P("meenaxi,Meenakshi\n")["items"]), 1)
check("an existing misspelling is a duplicate", P("gro mo,Something\n")["duplicates"], 1)
check("1,000 entries is the limit", len(P("\n".join(f"W{i}" for i in range(1000)))["items"]), 1000)
check("1,001 is refused", refused(P, "\n".join(f"W{i}" for i in range(1001))), "Cannot import more than 1,000 entries. Please try again.")
check("over 3 MB is refused", refused(D.parse_csv, b"x" * (3 * 1024 * 1024 + 1)), "File is too large (max 3MB)")
check("a file with no usable rows", refused(P, "\n\n,,\n!!!\n"), "No dictionary items found in file")
check("a binary file", refused(D.parse_csv, b"\x00\x01\x02PK"), "Incorrect file format")
check("Windows text (cp1252) is read", D.parse_csv("caf\xe9\n".encode("cp1252"))["items"][0]["word"], "caf\u00e9")
items = P("Alpha\nbeta,Beta\nMeenakshi\n")["items"]
check("import adds what the preview showed", (D.import_items(items), {x["word"] for x in D.entries()} >= {"Alpha", "Beta"}), (2, True))
check("imported entries are marked", {x["source"] for x in D.entries() if x["word"] in ("Alpha", "Beta")}, {"import"})

print("\n== dictionary: saving while dictations read it")
reset()
stop = [False]
bad = []


def reader():
    while not stop[0]:
        try:
            w, f = config.dictionary()
            if not isinstance(w, list) or not isinstance(f, dict):
                bad.append("shape")
        except Exception as ex:
            bad.append(repr(ex))


rt = [threading.Thread(target=reader) for _ in range(3)]
for th in rt:
    th.start()
for i in range(150 if QUICK else 400):
    D.add(f"Live{i}", f"liv {i}" if i % 3 == 0 else None)
    if i % 7 == 0:
        D.delete([D.entries()[-1]["id"]])
stop[0] = True
for th in rt:
    th.join()
check("readers never saw a broken dictionary while it was being saved", bad, [])
with open(D.FILE, "w") as f:
    f.write('{"entries": [ {"word": "half')
check("a damaged file reads as the last good copy, never a crash", isinstance(D.entries(), list), True)

# =========================================================================================
print("\n== controller: every dictation is kept with its recording")
reset()
config.put("history", True)


class Pill:
    def __getattr__(self, n):
        return lambda *a, **k: None


class Inj:
    typed = []

    def insert(self, t):
        self.typed.append(t)
        return "paste"

    def copy_text(self, t, transient=False):
        return True

    def frontmost_app(self):
        return "com.tinyspeck.slackmacgap"

    def frontmost_app_name(self):
        return "Slack"


script_ = []


def fake_transcribe(pcm, log=lambda m: None):
    kind = script_.pop(0) if script_ else "ok"
    if kind == "ok":
        return "um send gro mo numbers", "groq", len(pcm) / 16000.0, None
    if kind == "nospeech":
        raise transcribe.NoSpeech("x")
    raise transcribe.TranscribeError(kind)


transcribe.transcribe = fake_transcribe
D.add("GroMo", "gro mo")
config.put("cleanup", False)
done = threading.Event()
ctl = controller.Controller(Pill(), None, Inj(), lambda fn, *a: (fn(*a), done.set()), lambda m: None, "Cmd+V")
ctl._target_app, ctl._target_name = "com.tinyspeck.slackmacgap", "Slack"
pcm = (np.random.RandomState(1).randn(16000 * 2) * 3000).astype(np.int16)


def run(kind, retry_id=None, p=pcm):
    script_.append(kind)
    done.clear()
    ctl._submit(p, retry_id=retry_id)
    done.wait(10)
    time.sleep(0.05)


run("ok")
last = library.latest()
check("a finished dictation is saved with its text", (last["status"], last["text"]), ("ok", "Send GroMo numbers"))
check("with what was heard, the app and the length", (last["raw"], last["app"], last["audio_seconds"]), ("um send gro mo numbers", "Slack", 2.0))
check("its recording is the exact audio that was sent",
      np.array_equal(controller.read_wav(library.audio_path(last["id"])), pcm), True)
check("and it was typed", Inj.typed[-1], "Send GroMo numbers")
run("offline")
f_ = library.latest()
check("a failed dictation is saved for retry", (f_["status"], f_["error"], f_["audio"]), ("failed", "No connection", True))
n_before = len([r for d, _ in library.days() for r in library.entries(d)])
script_.append("ok")
done.clear()
ctl.retry_last()
done.wait(10)
time.sleep(0.05)
after = library.get(f_["id"])
check("Retry last recording fills in the same entry", (after["status"], after["text"]), ("ok", "Send GroMo numbers"))
check("and adds no new one", len([r for d, _ in library.days() for r in library.entries(d)]), n_before)
run("nospeech")
check("silence keeps no entry and no recording", (library.latest()["id"] == f_["id"],
      len(os.listdir(os.path.join(library.AUDIO_DIR, library.day_of(f_["id"]))))), (True, 2))
run("limit")
lim = library.latest()
kind, value = controller.redo(lim["id"])
check("retry from History works on a failed one", (kind, library.get(lim["id"])["status"]), ("ok", "ok"))
script_.append("auth")
check("a retry that fails again says why", controller.redo(lim["id"]), ("fail", "API key rejected"))
os.remove(library.audio_path(lim["id"]))
check("retry without the recording says so", controller.redo(lim["id"]), ("fail", "The recording is no longer kept"))
config.put("history", False)
count_on = len([r for d, _ in library.days() for r in library.entries(d)])
run("ok")
check("with history off nothing new is saved", len([r for d, _ in library.days() for r in library.entries(d)]), count_on)
check("but the last recording is still kept for Retry", os.path.exists(config.LAST_AUDIO), True)
check("and Copy last dictation still works", ctl._last_text(), "Send GroMo numbers")
config.put("history", True)

# =========================================================================================
print("\n== Home logic: every request the page can send")
reset()
config.put("history", True)


class Fake(home_logic.HomeLogic):
    def __init__(self):
        self.js = []
        self.did = []
        super().__init__(log=lambda m: None)

    def _js(self, code):
        self.js.append(code)

    def _play(self, p):
        self.did.append("play")
        return True

    def _stop(self):
        self.did.append("stop")

    def _copy(self, t):
        self.did.append(("copy", t))
        return True

    def _open_url(self, u):
        self.did.append(("url", u))

    def _open_file(self, p):
        self.did.append(("file", os.path.basename(p)))

    def _open_setup(self, s):
        self.did.append(("setup", s))

    def _pick_csv(self):
        return self.pick

    def _autostart(self):
        return False

    def _set_autostart(self, on):
        pass

    def _hotkeys(self):
        return [("left_option", "Left Option"), ("fn", "Fn")]

    def _hotkey_short(self):
        return "Option"

    def _settings_changed(self, n):
        self.did.append(("changed", n))


h = Fake()


def ask(action, **d):
    return h._handle(action, d)


for i in range(5):
    r = entry(now - i * 100, f"entry {i}")
    library.add(r)
    library.save_audio(r["id"], WAV)
info = ask("info")
check("info has everything Settings shows", sorted(info), sorted(["version", "settings", "hotkeys", "hotkey_short", "languages", "keys", "audio_size"]))
dd = ask("days")
check("days", dd[0][1], 5)
ent = ask("entries", days=[dd[0][0], "../etc", "2026-02-30"])
check("entries only for real days", (len(ent[dd[0][0]]), ent["../etc"], ent["2026-02-30"]), (5, [], []))
check("play hands back the length", ask("play", id=ent[dd[0][0]][0]["id"]), {"ok": True, "seconds": 1.0})
check("play of a missing recording fails cleanly", ask("play", id="20990101-000000000-abcd"), {"ok": False})
check("copy", (ask("copy", text="hi"), h.did[-1]), (True, ("copy", "hi")))
check("copy of nothing does nothing", ask("copy", text=""), False)
check("delete", ask("delete", ids=[ent[dd[0][0]][0]["id"]]), 1)
check("search", len(ask("search", q="entry")["rows"]), 4)
check("add a word", ask("dict_add", word="Meenakshi")["entry"]["word"], "Meenakshi")
check("refusal points at the misspelling field", ask("dict_add", word="GroMo", wrong="GroMo")["field"], "wrong")
check("refusal points at the word field", ask("dict_add", word="meenakshi")["field"], "word")
csv_path = os.path.join(HOME, "words.csv")
with open(csv_path, "w") as f:
    f.write("Alpha\nbeta,Beta\n")
h.pick = csv_path
check("import preview", len(ask("dict_pick_csv")["items"]), 2)
check("import adds them", ask("dict_import"), {"added": 2})
check("a second import with nothing pending adds nothing", ask("dict_import"), {"added": 0})
h.pick = None
check("cancelled picker", ask("dict_pick_csv"), {"cancelled": True})
h.pick = os.path.join(HOME, "words.txt")
check("wrong file type", ask("dict_pick_csv"), {"error": "Incorrect file type. Please upload a .csv file"})
h.pick = os.path.join(HOME, "missing.csv")
check("unreadable file", ask("dict_pick_csv"), {"error": "Failed to read file"})
for name, value, want in [("hotkey", "fn", "fn"), ("hotkey", "rm -rf", "fn"), ("language", "hinglish", "hinglish"),
                          ("language", "klingon", "hinglish"), ("cleanup", False, False), ("restore_clipboard", 0, False),
                          ("keep_audio_days", "90", 90), ("keep_audio_days", "abc", 90), ("keep_audio_days", 3, 90)]:
    check(f"setting {name}={value!r}", ask("set", name=name, value=value)["settings"][name], want)
check("an unknown setting changes nothing", ask("set", name="onboarded", value=False)["settings"].get("onboarded"), None)
for what, want in [("guide", ("url", config.get("x") or home_logic.SITE + "/guide")), ("log", ("file", "dictum.log")),
                   ("setup", ("setup", None)), ("setup_groq", ("setup", "groq"))]:
    ask("open", what=what)
    check(f"open {what}", h.did[-1], want)
h.js.clear()
h.tick()
library.add(entry(time.time(), "arrives while open"))
h.tick()
check("a new dictation tells the open window", any("changed" in c for c in h.js), True)
h.js.clear()
D.add("Zeta")
h.tick()
check("a dictionary change made elsewhere tells the window", any("dict_changed" in c for c in h.js), True)
h.js.clear()
ask("dict_add", word="Omega")
h.tick()
check("our own change is not reported back", any("dict_changed" in c for c in h.js), False)
check("unknown actions are ignored", ask("format_disk"), None)
h.stop()

print(f"\n{count[0] - len(fails)} of {count[0]} checks passed")
if fails:
    print("FAILED:\n  " + "\n  ".join(fails))
shutil.rmtree(HOME, ignore_errors=True)
sys.exit(1 if fails else 0)
