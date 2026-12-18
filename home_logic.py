"""
What the Home window does, shared by the Mac and Windows apps.

The page (home_page.py) sends {action, rid, ...}; every request runs on one
worker thread, in order, and is answered with dictum.reply(rid, result).
Retrying a recording runs on its own thread and reports with the 'retried'
event. A poll each second tells the page when the library or the dictionary
changed on disk (a new dictation, or a change made elsewhere).

A platform subclass provides:
  _js(code)              run JavaScript in the page (any thread)
  _play(path) -> bool    play a WAV file; _stop() stops it
  _copy(text) -> bool    put text on the clipboard
  _open_url(url)         open a link
  _open_file(path)       show a file (the log)
  _open_setup(step)      open the setup window at 'mic', 'groq', 'deepgram' or the start
  _pick_csv() -> path    ask for a .csv file; None if cancelled
  _autostart() -> bool, _set_autostart(on) -> bool
  _hotkeys() -> [(id, label)], _hotkey_short() -> str
  _settings_changed(name)   let the running app react (menus, the pill's key glyph)
"""

import json
import os
import queue
import threading

import config
import controller
import dictionary
import library
from version import SITE, VERSION

LANGS = [("en", "English"), ("hinglish", "Hindi + English")]
_SETTINGS = ("hotkey", "language", "cleanup", "restore_clipboard", "history", "keep_audio_days")


def human_size(n):
    if n < 1024 * 1024:
        return "under 1 MB" if n else "no space"
    if n < 1024 ** 3:
        return f"{n / 1024 / 1024:.0f} MB"
    return f"{n / 1024 ** 3:.1f} GB"


class HomeLogic:

    def __init__(self, log=print, guide_url=None):
        self._log = log
        self._guide = guide_url or SITE + "/guide"
        self._jobs = queue.Queue()
        self._pending_import = []
        self._stamps = (None, None)
        self._alive = True
        threading.Thread(target=self._work, name="home", daemon=True).start()

    # -- from the page ------------------------------------------------------------------

    def on_message(self, data):
        """Called by the platform with the page's message (a dict). Never blocks."""
        self._jobs.put(data)

    def stop(self):
        self._alive = False
        self._jobs.put(None)
        try:
            self._stop()
        except Exception:
            pass

    def _work(self):
        while True:
            data = self._jobs.get()
            if data is None:
                return
            rid = data.get("rid")
            try:
                result = self._handle(str(data.get("action")), data)
            except Exception as e:
                self._log(f"home: {data.get('action')} failed: {e}")
                result = None
            if rid is not None:
                self._reply(rid, result)

    def _reply(self, rid, result):
        self._js(f"dictum.reply({int(rid)}, {json.dumps(result, ensure_ascii=False)})")

    def event(self, name, data=None):
        self._js(f"dictum.event({json.dumps(name)}, {json.dumps(data, ensure_ascii=False)})")

    # -- the poll -------------------------------------------------------------------------

    def tick(self):
        """Call about once a second while the window is open (any thread)."""
        try:
            stamps = (library.stamp(), _stat(dictionary.FILE))
        except Exception:
            return
        old = self._stamps
        self._stamps = stamps
        if old[0] is not None and stamps[0] != old[0]:
            self.event("changed")
        if old[1] is not None and stamps[1] != old[1]:
            self.event("dict_changed")

    def _quiet(self):
        """After our own change, do not report it back as an outside change."""
        try:
            self._stamps = (library.stamp(), _stat(dictionary.FILE))
        except Exception:
            pass

    # -- actions --------------------------------------------------------------------------

    def _handle(self, action, d):
        if action == "info":
            return self.info()
        if action == "days":
            return [[day, n] for day, n in library.days()]
        if action == "entries":
            return {day: library.entries(day) for day in (d.get("days") or [])[:40]}
        if action == "search":
            rows, more = library.search(str(d.get("q") or ""), d.get("day") or None)
            return {"rows": rows, "more": more}
        if action == "stats":
            return library.stats()
        if action == "copy":
            text = d.get("text")
            return bool(text) and bool(self._copy(str(text)))
        if action == "play":
            path = library.audio_path(str(d.get("id")))
            if not path or not os.path.exists(path):
                return {"ok": False}
            seconds = _wav_seconds(path)
            return {"ok": bool(self._play(path)), "seconds": seconds}
        if action == "stop":
            self._stop()
            return True
        if action == "retry":
            entry_id = str(d.get("id"))
            threading.Thread(target=self._retry, args=(entry_id,), daemon=True).start()
            return True
        if action == "delete":
            n = library.delete([str(i) for i in d.get("ids") or []])
            self._quiet()
            return n
        if action == "delete_all":
            self._stop()
            library.delete_all()
            self._quiet()
            return True
        if action == "dict_list":
            return dictionary.entries()
        if action == "dict_add":
            return self._dict(lambda: {"entry": dictionary.add(d.get("word"), d.get("wrong") or None)})
        if action == "dict_edit":
            def edit():
                entry, changed = dictionary.edit(str(d.get("id")), d.get("word"), d.get("wrong") or None)
                return {"entry": entry, "changed": changed}
            return self._dict(edit)
        if action == "dict_delete":
            n = dictionary.delete([str(i) for i in d.get("ids") or []])
            self._quiet()
            return n
        if action == "dict_pick_csv":
            return self._pick()
        if action == "dict_import":
            items, self._pending_import = self._pending_import, []
            added = dictionary.import_items(items)
            self._quiet()
            self._log(f"dictionary: imported {added} entries")
            return {"added": added}
        if action == "set":
            return self._set(str(d.get("name")), d.get("value"))
        if action == "open":
            self._open(str(d.get("what")))
            return True
        return None

    def info(self):
        s = {k: config.get(k) for k in _SETTINGS}
        s["keep_audio_days"] = library.keep_audio_days()
        try:
            s["autostart"] = bool(self._autostart())
        except Exception:
            s["autostart"] = False
        return {
            "version": VERSION,
            "settings": s,
            "hotkeys": [[k, label] for k, label in self._hotkeys()],
            "hotkey_short": self._hotkey_short(),
            "languages": [[k, v] for k, v in LANGS],
            "keys": {"groq": bool(config.get_key("groq")), "deepgram": bool(config.get_key("deepgram"))},
            "audio_size": human_size(library.audio_bytes()),
        }

    def _dict(self, fn):
        try:
            out = fn()
        except dictionary.Invalid as e:
            msg = str(e)
            return {"error": msg, "field": "wrong" if "misspelling" in msg.lower() or "corrects to" in msg else "word"}
        self._quiet()
        return out

    def _pick(self):
        try:
            path = self._pick_csv()
        except Exception as e:
            self._log(f"home: file picker failed: {e}")
            return {"error": "Failed to read file"}
        if not path:
            return {"cancelled": True}
        if not str(path).lower().endswith(".csv"):
            return {"error": "Incorrect file type. Please upload a .csv file"}
        try:
            if os.path.getsize(path) > dictionary.MAX_FILE:
                return {"error": "File is too large (max 3MB)"}
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return {"error": "Failed to read file"}
        try:
            res = dictionary.parse_csv(data)
        except dictionary.Invalid as e:
            return {"error": str(e)}
        self._pending_import = res["items"]
        return res

    def _set(self, name, value):
        if name == "autostart":
            self._set_autostart(bool(value))
            config.put("autostart", bool(self._autostart()))
        elif name == "hotkey":
            if value in dict(self._hotkeys()):
                config.put("hotkey", value)
        elif name == "language":
            if value in dict(LANGS):
                config.put("language", value)
        elif name in ("cleanup", "restore_clipboard", "history"):
            config.put(name, bool(value))
        elif name == "keep_audio_days":
            try:
                value = int(value)
            except (TypeError, ValueError):
                return self.info()
            if value in library.KEEP_AUDIO_CHOICES:
                config.put("keep_audio_days", value)
                removed = library.purge()
                if removed:
                    self._log(f"history: removed {removed} recordings after the period changed")
                    self._quiet()
        else:
            return self.info()
        try:
            self._settings_changed(name)
        except Exception as e:
            self._log(f"home: settings change error: {e}")
        return self.info()

    def _open(self, what):
        if what == "guide":
            self._open_url(self._guide)
        elif what == "log":
            self._open_file(config.LOG_FILE)
        elif what == "setup":
            self._open_setup(None)
        elif what in ("setup_groq", "setup_deepgram", "setup_mic"):
            self._open_setup(what[6:])

    def _retry(self, entry_id):
        row = library.get(entry_id)
        kind, value = controller.redo(entry_id, self._log, (row or {}).get("app_id") or "")
        self._log("history: retried a recording" if kind == "ok" else f"history: retry failed: {value}")
        self._quiet()
        self.event("retried", {"id": entry_id, "kind": kind, "value": value, "entry": library.get(entry_id)})


def _stat(path):
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _wav_seconds(path):
    import wave
    try:
        with wave.open(path) as w:
            return round(w.getnframes() / float(w.getframerate()), 3)
    except Exception:
        return 0
