"""
Run the Home window's real page and logic in a browser, against a throwaway
Dictum folder full of sample dictations. Nothing touches your own history.

  .venv/bin/python tests/home_harness.py [port] [--empty] [--platform win]

The page talks to HomeLogic over HTTP instead of WKWebView / WebView2:
POST /msg runs one request; GET /js hands the page the JavaScript the logic
wanted to run (replies and events). /state shows what the fake platform did.
"""

import json
import math
import os
import random
import struct
import sys
import tempfile
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = tempfile.mkdtemp(prefix="dictum-home-")
os.environ["HOME"] = HOME
os.environ["APPDATA"] = HOME
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402

config.get_key = lambda name: {"groq": "gsk_test", "deepgram": None}.get(name)

import controller  # noqa: E402
import dictionary  # noqa: E402
import home_logic  # noqa: E402
import home_page  # noqa: E402
import library  # noqa: E402

PORT = int(next((a for a in sys.argv[1:] if a.isdigit()), 4199))
PLATFORM = "win" if "--platform" in sys.argv and sys.argv[sys.argv.index("--platform") + 1] == "win" else "mac"

SAMPLES = [
    "Hey, let's meet on Wednesday.",
    "I think we should move the launch to next month.",
    "Three things for tomorrow:\n1. Finish the deck\n2. Call the vendor\n3. Book flights to Mumbai",
    "Send the Q3 deck to Aarav and Meenakshi before the review.",
    "Can you share the GroMo numbers from last week? I want to compare conversion by city.",
    "Kal ki meeting cancel kar do, we will sync on Friday instead.",
    "Reminder to renew the domain, it's due on the 28th.",
    "The CricRocket retention dashboard needs a weekly cohort view, not just daily actives.",
    "Draft a short note to the team: great work on the IPL launch, numbers are up 27% week on week.",
    "Okay so the plan is simple. We ship the Windows build on Monday, then the Mac update the same evening, "
    "and we watch the crash logs for a full day before we tell anyone. If anything looks off we roll back. "
    "I would rather lose a day than lose trust.",
    "Emoji test 🚀 and naïve café résumé, plus “curly quotes” and it’s fine.",
    "<script>alert('x')</script> & <b>not bold</b>",
]
RAW = {
    0: "hey um let's meet tomorrow no wait let's meet on wednesday",
    1: "so I I think we should we should move the launch to uh next month",
    3: "send the q3 deck to arav and meenaxi before the review",
}
APPS = ["Slack", "Notes", "Mail", "WhatsApp", "Chrome", "Notion", ""]


def tone(seconds, freq=220.0):
    n = int(16000 * seconds)
    return b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * freq * i / 16000) * (0.5 + 0.5 * math.sin(i / 3000))))
                    for i in range(n))


def wav(pcm):
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    return buf.getvalue()


def seed():
    config.put("history", True)
    rng = random.Random(7)
    now = time.time()
    clip = wav(tone(1.2))
    made = 0
    for back in [0, 0, 0, 1, 1, 2, 3, 5, 6, 9, 13, 20, 33, 41, 64, 90, 120, 200, 380, 400]:
        for k in range(rng.randint(1, 4)):
            t = now - back * 86400 - rng.randint(0, 6 * 3600) - k * 600
            if back == 0:
                t = now - k * 900 - 60
            i = rng.randrange(len(SAMPLES))
            eid = library.new_id(t)
            failed = (back in (1, 9) and k == 0)
            if back < 30:
                library.save_audio(eid, clip)
            row = {"id": eid, "t": round(t, 3), "app": rng.choice(APPS), "app_id": "", "audio_seconds": 1.2}
            if failed:
                row.update(status="failed", error=rng.choice(["No connection", "Daily free limit reached"]), text="", raw="", engine="", seconds=0)
            else:
                text = SAMPLES[i]
                row.update(status="ok", text=text, raw=RAW.get(i, text.lower().replace(",", "")), engine="groq",
                           seconds=round(rng.uniform(1.5, 40), 1))
            library.add(row)
            made += 1
    for w in ["Meenakshi", "GroMo", "CricRocket", "Aarav"]:
        dictionary.add(w)
    dictionary.add("Quillmark", "quil mart")
    dictionary.add("Wispr Flow", "whisper flow")
    return made


class FakeHome(home_logic.HomeLogic):
    def __init__(self):
        self.out = []
        self.did = []
        self.lock = threading.Lock()
        self.pick_path = None
        self.autostart_on = True
        super().__init__(log=lambda m: print("[log]", m, flush=True))

    def _js(self, code):
        with self.lock:
            self.out.append(code)

    def _play(self, path):
        self.did.append(["play", os.path.basename(path)])
        return True

    def _stop(self):
        self.did.append(["stop"])

    def _copy(self, text):
        self.did.append(["copy", text])
        return True

    def _open_url(self, url):
        self.did.append(["url", url])

    def _open_file(self, path):
        self.did.append(["file", os.path.basename(path)])

    def _open_setup(self, step):
        self.did.append(["setup", step])

    def _pick_csv(self):
        self.did.append(["pick"])
        return self.pick_path

    def _autostart(self):
        return self.autostart_on

    def _set_autostart(self, on):
        self.autostart_on = on

    def _hotkeys(self):
        if PLATFORM == "win":
            return [("left_alt", "Left Alt"), ("right_alt", "Right Alt"), ("right_ctrl", "Right Ctrl")]
        import hotkey
        return [(k, v[0]) for k, v in hotkey.KEYS.items()]

    def _hotkey_short(self):
        return "Alt" if PLATFORM == "win" else "⌥ Option"

    def _settings_changed(self, name):
        self.did.append(["changed", name])


# Retry without spending quota: a fake transcription that takes a moment.
def fake_redo(entry_id, log=lambda m: None, app_id=""):
    time.sleep(0.8)
    row = library.get(entry_id) or {}
    if os.environ.get("FAIL_RETRY"):
        library.update(entry_id, status="failed", error="No connection")
        return "fail", "No connection"
    text = (row.get("text") or "Transcribed again from the saved recording.")
    library.update(entry_id, status="ok", error=None, text=text, raw=text.lower(), engine="groq", seconds=1.2,
                   retried=int(time.time()))
    return "ok", text


controller.redo = fake_redo

SHIM = """<script>
window.pywebview = {api: {message(s){ fetch('/msg', {method:'POST', body:s}); }}};
(async function poll(){ for(;;){ try{ const r = await fetch('/js'); const list = await r.json(); for (const c of list) { try{ (0,eval)(c); }catch(e){ console.error(e); } } }catch(e){} await new Promise(r=>setTimeout(r,120)); } })();
setInterval(()=>fetch('/tick'), 1000);
</script>"""


def main():
    if "--empty" not in sys.argv:
        print("seeded", seed(), "dictations in", HOME, flush=True)
    home = FakeHome()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, kind="application/json"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.startswith("/js"):
                with home.lock:
                    out, home.out = home.out, []
                return self._send(200, json.dumps(out))
            if self.path.startswith("/tick"):
                home.tick()
                return self._send(200, "{}")
            if self.path.startswith("/state"):
                return self._send(200, json.dumps({"did": home.did, "home": HOME}))
            tab = "history"
            plat = "win" if "platform=win" in self.path else PLATFORM
            if "tab=" in self.path:
                tab = self.path.split("tab=")[1].split("&")[0]
            import importlib
            importlib.reload(home_page)                # pick up page edits without a restart
            page = home_page.build(plat, tab).replace("<script>", SHIM + "<script>", 1)
            return self._send(200, page, "text/html; charset=utf-8")

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n).decode()
            if self.path.startswith("/pick"):
                home.pick_path = json.loads(body).get("path")
                return self._send(200, "{}")
            if self.path.startswith("/add"):          # simulate a new dictation arriving
                eid = library.new_id()
                library.save_audio(eid, wav(tone(0.8, 330)))
                library.add({"id": eid, "t": time.time(), "app": "Slack", "status": "ok",
                             "text": json.loads(body).get("text", "A brand new dictation."), "raw": "", "engine": "groq", "seconds": 0.8})
                return self._send(200, json.dumps({"id": eid}))
            home.on_message(json.loads(body))
            return self._send(200, "{}")

    print(f"http://localhost:{PORT}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
