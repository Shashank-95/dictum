"""
Stress test of the speech pipeline against a simulated network. No API calls.

  python tests/stress_sim.py            every scenario
  python tests/stress_sim.py quick      fewer runs per scenario

Each scenario replaces the network with a scripted one (outages, rate limits,
bad keys, garbage replies, stalls, bursty packet loss) and pushes dictations of
several lengths through transcribe + cleanup, several at a time. It checks:

  - every dictation ends in text or in a classified error, never a crash
  - the text is the words that were "spoken" (nothing dropped or invented)
  - how long the user waited (median / p95 / worst)
  - threads and memory return to where they started (no leaks)
"""
import os
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="vt-stress-")
os.environ["HOME"] = HOME                       # never touch the real app data
os.environ["APPDATA"] = HOME                    # (Windows keeps it here)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import random
try:
    import resource
except ImportError:                             # Windows
    resource = None
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests

import config

os.makedirs(config.CONFIG_DIR, exist_ok=True)
with open(config.CONFIG_FILE, "w") as f:
    json.dump({"groq": "test", "deepgram": "test"}, f)
with open(config.DICT_FILE, "w") as f:
    f.write("SkyLark\n")                    # the personal vocabulary these scenarios rely on

import cleanup
import transcribe

QUICK = len(sys.argv) > 1 and sys.argv[1] == "quick"
rng = random.Random(11)

SPOKEN = "um so I think the sky lark numbers look fine and we should ship on Friday"
WHISPER_HEARS = "Um, so I think the SkyLark numbers look fine and we should ship on Friday."
DEEPGRAM_HEARS = "Um, so I think the sky lark numbers look fine and we should ship on Friday."
CLEAN = "So I think the SkyLark numbers look fine and we should ship on Friday."
MUST = ["SkyLark", "numbers", "ship", "Friday"]


class Fake:
    def __init__(self, body=None, status=200, headers=None, bad_json=False):
        self.status_code, self._body = status, body
        self.headers, self._bad = headers or {}, bad_json

    def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)


def service_of(url):
    if "audio/transcriptions" in url:
        return "whisper"
    return "deepgram" if "deepgram" in url else "llm"


def good(svc, kw, repeat=1):
    if svc == "whisper":
        text = WHISPER_HEARS if repeat == 1 else " ".join(f"Item {i}. {WHISPER_HEARS}" for i in range(repeat))
        return Fake({"segments": [{"text": text, "start": 0, "end": 4, "avg_logprob": -0.1,
                                   "compression_ratio": 1.2, "no_speech_prob": 0.01}]})
    if svc == "deepgram":
        return Fake({"results": {"channels": [{"alternatives": [
            {"transcript": DEEPGRAM_HEARS if repeat == 1 else
             " ".join(f"Item {i}. {DEEPGRAM_HEARS}" for i in range(repeat))}]}]}})
    user = kw["json"]["messages"][1]["content"]
    body = user.split("<transcript>")[1].split("</transcript>")[0].strip()
    return Fake({"choices": [{"message": {"content": body.replace("Um, so", "So").replace("um, ", "")
                                          .replace("sky lark", "SkyLark")}}]})


LAT = {"whisper": 0.55, "deepgram": 0.9, "llm": 0.28}


# -- behaviours: fn(svc, attempt, kw) -> Fake or raises ------------------------------

def ok(svc, attempt, kw):
    time.sleep(max(0.08, rng.gauss(LAT[svc], LAT[svc] * 0.15)) + (0.08 if attempt else 0))
    return good(svc, kw, repeat=kw.get("_repeat", 1))


def blackhole(svc, attempt, kw):
    time.sleep(kw["timeout"][0])
    raise requests.ConnectTimeout("injected")


def refused(svc, attempt, kw):
    time.sleep(0.01)
    raise requests.ConnectionError("injected: network unreachable")


def stall(svc, attempt, kw):
    time.sleep(kw["timeout"][1])
    raise requests.ReadTimeout("injected")


def http(code, headers=None):
    def fn(svc, attempt, kw):
        time.sleep(0.12)
        return Fake({}, status=code, headers=headers or {})
    return fn


def garbage(svc, attempt, kw):
    time.sleep(0.2)
    return Fake(bad_json=True)


def empty(svc, attempt, kw):
    time.sleep(0.4)
    if svc == "whisper":
        return Fake({"segments": [], "text": ""})
    return Fake({"results": {"channels": [{"alternatives": [{"transcript": ""}]}]}})


def slow(seconds):
    def fn(svc, attempt, kw):
        time.sleep(seconds)
        return good(svc, kw)
    return fn


def llm_reply(text):
    def fn(svc, attempt, kw):
        time.sleep(0.3)
        return Fake({"choices": [{"message": {"content": text}}]})
    return fn


_burst = {"until": 0.0}


def flaky(rate):
    def fn(svc, attempt, kw):
        now = time.time()
        if now < _burst["until"] or rng.random() < rate:
            if rng.random() < 0.3:
                _burst["until"] = max(_burst["until"], now + rng.uniform(0.5, 2.5))
            time.sleep(kw["timeout"][0] if rng.random() < 0.6 else kw["timeout"][1])
            raise requests.ConnectTimeout("injected")
        return ok(svc, attempt, kw)
    return fn


def whisper_hallucinates(svc, attempt, kw):
    time.sleep(0.5)
    seg = lambda t, a, b, lp, nsp: {"text": t, "start": a, "end": b, "avg_logprob": lp,
                                    "compression_ratio": 1.1, "no_speech_prob": nsp}
    return Fake({"segments": [seg(WHISPER_HEARS, 0, 4, -0.1, 0.01),
                              seg(" Thank you.", 6.5, 7, -0.6, 0.4),
                              seg(" Thanks for watching!", 9, 10, -0.9, 0.7)]})


# scenario: (name, {service: behaviour}, expectation)
# expectation: "clean" = LLM-cleaned text, "text" = correct words (clean-up optional),
#              or an error kind
ALL = {"whisper": ok, "deepgram": ok, "llm": ok}
SCENARIOS = [
    ("healthy",                        {}, "clean"),
    ("10% bursty packet loss",         {s: flaky(0.10) for s in ALL}, "text"),
    ("25% bursty packet loss",         {s: flaky(0.25) for s in ALL}, "text*"),
    ("50% bursty packet loss",         {s: flaky(0.50) for s in ALL}, "text*"),
    ("Groq unreachable (blackhole)",   {"whisper": blackhole, "llm": blackhole}, "text"),
    ("Deepgram unreachable",           {"deepgram": blackhole}, "clean"),
    ("Whisper stalls mid-reply",       {"whisper": stall}, "text"),
    ("Whisper slow (4 s)",             {"whisper": slow(4.0)}, "text"),
    ("Whisper daily limit (429)",      {"whisper": http(429, {"retry-after": "600"})}, "clean"),
    ("Deepgram out of credit (402)",   {"deepgram": http(402)}, "clean"),
    ("All clean-up models limited",    {"llm": http(429, {"retry-after": "600"})}, "text"),
    ("Clean-up stalls",                {"llm": stall}, "text"),
    ("Clean-up returns a summary",     {"llm": llm_reply("Numbers fine.")}, "text"),
    ("Clean-up returns nothing",       {"llm": llm_reply("")}, "text"),
    ("Clean-up returns garbage JSON",  {"llm": garbage}, "text"),
    ("Groq key rejected (401)",        {"whisper": http(401), "llm": http(401)}, "text"),
    ("Groq server errors (500)",       {"whisper": http(500), "llm": http(503)}, "text"),
    ("Whisper garbage JSON",           {"whisper": garbage}, "text"),
    ("Whisper phantom phrases",        {"whisper": whisper_hallucinates, "deepgram": blackhole}, "clean"),
    ("Both keys rejected",             {"whisper": http(401), "deepgram": http(401)}, "auth"),
    ("Both rate-limited",              {"whisper": http(429), "deepgram": http(429)}, "limit"),
    ("Fully offline (instant refuse)", {s: refused for s in ALL}, "offline"),
    ("Fully offline (blackhole)",      {s: blackhole for s in ALL}, "offline"),
    ("Engines hear nothing",           {"whisper": empty, "deepgram": empty}, "nospeech"),
]

_now = {"table": dict(ALL), "repeat": 1}
_calls = {"whisper": 0, "deepgram": 0, "llm": 0}
_calls_lock = threading.Lock()


def fake_post(service, attempt, url, **kw):
    svc = service_of(url)
    with _calls_lock:
        _calls[svc] += 1
    kw["_repeat"] = _now["repeat"]
    return _now["table"][svc](svc, attempt, kw)


transcribe.post = fake_post
transcribe.warm = lambda: None


def speech(seconds, seed=1):
    """Speech-shaped test signal: bursts of tone separated by short pauses."""
    t = np.arange(int(16000 * seconds))
    env = (np.sin(t / 2600.0) > -0.3)
    noise = np.random.default_rng(seed).normal(0, 30, len(t))
    return (np.sin(t / 9.0) * 4000 * env + noise).astype(np.int16)


def dictate(pcm):
    logs = []
    t0 = time.time()
    try:
        raw, engine, secs, alt = transcribe.transcribe(pcm, logs.append)
    except transcribe.NoSpeech:
        return time.time() - t0, "nospeech", None, logs
    except transcribe.TranscribeError as e:
        return time.time() - t0, e.kind, None, logs
    except Exception as e:                                  # must never happen
        return time.time() - t0, "CRASH:" + type(e).__name__, None, logs
    try:
        out = cleanup.cleanup(raw, "", logs.append, alt)
    except Exception as e:
        return time.time() - t0, "CRASH:" + type(e).__name__, None, logs
    return time.time() - t0, "ok", out, logs


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * q))]


def rss_mb():
    if resource is not None:
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    import psutil
    return psutil.Process().memory_info().peak_wset / 1e6


def run_scenario(name, table, expect, n, pcm, workers):
    _now["table"] = dict(ALL, **table)
    _burst["until"] = 0.0
    transcribe._cooldown.clear()
    cleanup._cooldown.clear()
    with ThreadPoolExecutor(workers) as pool:
        res = list(pool.map(lambda _: dictate(pcm), range(n)))
    lat = [r[0] for r in res]
    wrong = []
    cleaned = 0
    for dt, status, out, logs in res:
        if expect in ("clean", "text", "text*"):
            if status != "ok":
                if not (expect == "text*" and status == "offline"):
                    wrong.append(f"{status} | " + " | ".join(logs)[:240])
                continue
            missing = [m for m in MUST if m not in out]
            if missing or len(out.split()) > 18:
                wrong.append(f"bad text {out!r}")
            cleaned += out == CLEAN
            if expect == "clean" and out != CLEAN:
                wrong.append(f"not cleaned {out!r}")
        elif status != expect:
            wrong.append(f"got {status} want {expect}")
    failed_ok = sum(1 for r in res if r[1] != "ok")
    print(f"{'PASS' if not wrong else 'FAIL'} | {name:32s} | {n:4d} | {pct(lat, .5):5.2f}s | "
          f"{pct(lat, .95):5.2f}s | {max(lat):5.2f}s | {failed_ok:3d} | {100 * cleaned // n:3d}%", flush=True)
    for w in wrong[:3]:
        print("        ", w)
    return not wrong


def main():
    bad = 0
    threads0 = threading.active_count()
    n = 12 if QUICK else 60
    short = speech(4)
    print(f"temp home {HOME}")
    print("result | scenario (4 s dictation)        | runs | median |  p95  | worst | errors | cleaned")
    for name, table, expect in SCENARIOS:
        heavy = any(f in (blackhole, stall) for f in table.values())
        lossy = "packet loss" in name       # one user dictates one at a time: loss is tested in sequence
        runs = max(6, n // 3) if heavy else (n // 2 if lossy else n)
        bad += not run_scenario(name, table, expect, runs, short, 1 if lossy else 6)

    print("\n-- long dictations (healthy network; the text grows with the audio) --")
    for seconds, rep in ((45, 10), (300, 60), (900, 180), (1200, 240)):
        _now["table"], _now["repeat"] = dict(ALL), rep
        transcribe._cooldown.clear(); cleanup._cooldown.clear()
        pcm = speech(seconds)
        for k in _calls:
            _calls[k] = 0
        dt, status, out, logs = dictate(pcm)
        parts = len(transcribe._split(transcribe.prepare(pcm)))
        want = rep * parts * (len(WHISPER_HEARS.split()) + 2)
        got = len(out.split()) if out else 0
        okay = (status == "ok" and out.count("Friday") == rep * parts
                and out.count("SkyLark") == rep * parts and out.count("Item") == rep * parts)
        bad += not okay
        print(f"{'PASS' if okay else 'FAIL'} | {seconds // 60:2d}m{seconds % 60:02d}s audio | {parts} part(s) | "
              f"{want} words in, {got} out | {dt:.2f}s | calls {dict(_calls)}", flush=True)
    _now["repeat"] = 1

    print("\n-- pile-up: 40 dictations at once on a 25% loss network (must not crash or garble) --")
    okay = run_scenario("40 concurrent, 25% loss", {s: flaky(0.25) for s in ALL}, "text*", 40, short, 40)
    bad += not okay

    print("\n-- soak: leaks --")
    _now["table"] = dict(ALL, **{s: flaky(0.10) for s in ALL})
    rss0 = rss_mb()
    soak_n = 60 if QUICK else 400
    with ThreadPoolExecutor(8) as pool:
        res = list(pool.map(lambda _: dictate(short), range(soak_n)))
    crashes = [r for r in res if r[1].startswith("CRASH")]
    time.sleep(16)                                   # let abandoned hedges time out
    leaked = threading.active_count() - threads0
    grew = rss_mb() - rss0
    okay = not crashes and leaked <= 2 and grew < 60
    bad += not okay
    print(f"{'PASS' if okay else 'FAIL'} | {soak_n} dictations, 10% loss | crashes {len(crashes)} | "
          f"threads left over {leaked} | memory growth {grew:.0f} MB")
    print(f"\n{'ALL PASS' if not bad else str(bad) + ' FAILED'}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
