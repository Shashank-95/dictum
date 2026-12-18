"""
Speech to text, built for an unreliable network.

Two engines hear every dictation at the same time:

  Groq  whisper-large-v3   preferred text
  Deepgram  nova-3         second hearing, and the answer if Whisper is late

Whichever is usable first is delivered, so a stalled connection to one
service costs nothing. When both answer, the second hearing is handed to the
clean-up step to settle words the first one may have misheard.

Each engine call is itself hedged: if a request has not come back in the time
a healthy one takes, a duplicate goes out on a fresh connection, and again
after that, until one answers or the deadline passes. Connections are kept
open between dictations and re-warmed the moment the hotkey goes down.

(whisper-large-v3-turbo is deliberately not used: on real recordings it
misheard words that both engines above got right.)
"""

import io
import queue
import re
import time
import wave
import threading

import numpy as np
import requests
from requests.adapters import HTTPAdapter

import config

RATE = 16000

_GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
_DG_URL   = "https://api.deepgram.com/v1/listen"
_WARM     = {"groq": "https://api.groq.com/", "deepgram": "https://api.deepgram.com/"}

WHISPER = "whisper-large-v3"
DEEPGRAM = "deepgram"

_CHUNK_SECONDS  = 8 * 60                    # 15 MB of audio; Groq's free tier takes 25 MB

_sessions = {}
_sess_lock = threading.Lock()
_cooldown = {}                              # engine -> unix time it is rate-limited until
_trouble = {}                               # service -> unix time a connection last failed


class NoSpeech(Exception):
    """Nothing intelligible was recorded."""


class TranscribeError(Exception):
    """Every engine failed. .kind is 'auth', 'limit', 'offline', 'mic' or 'error'."""
    def __init__(self, kind, detail=""):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind


# -- connections -----------------------------------------------------------------

def _new_session():
    s = requests.Session()
    s.mount("https://", HTTPAdapter(pool_connections=4, pool_maxsize=8))
    return s


def session(service, fresh=False):
    """Shared keep-alive session per service. fresh=True gives a brand-new one."""
    if fresh:
        return _new_session()
    with _sess_lock:
        s = _sessions.get(service)
        if s is None:
            s = _sessions[service] = _new_session()
        return s


def adopt(service, s):
    """A fresh session just proved it works: make it the shared one."""
    with _sess_lock:
        _sessions[service] = s


def warm():
    """Open (or refresh) connections while the user is still speaking."""
    def go(service):
        try:
            session(service).get(_WARM[service], timeout=(3, 3))
        except Exception:
            try:
                s = _new_session()
                s.get(_WARM[service], timeout=(3, 3))
                adopt(service, s)
            except Exception:
                pass
    for service in ("groq", "deepgram"):
        if config.get_key(service):
            threading.Thread(target=go, args=(service,), daemon=True).start()


def retryable(exc):
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.status_code >= 500 or exc.response.status_code == 408
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


def hedged(fn, stagger, deadline, attempts=5):
    """
    Run fn(attempt) until one call succeeds. A new attempt starts whenever the
    running ones have been silent for `stagger` seconds, or as soon as one fails
    with a retryable error. Returns the first result; raises the last error.
    """
    out = queue.Queue()
    started = [0]

    def run(i):
        try:
            out.put((True, fn(i)))
        except Exception as e:
            out.put((False, e))

    def launch():
        i = started[0]
        started[0] += 1
        threading.Thread(target=run, args=(i,), daemon=True).start()

    t_end = time.time() + deadline
    launch()
    running, last = 1, None
    while running:
        left = t_end - time.time()
        if left <= 0:
            break
        can_launch = started[0] < attempts
        try:
            ok, val = out.get(timeout=min(stagger, left) if can_launch else left)
        except queue.Empty:
            if can_launch:
                launch()
                running += 1
            continue
        running -= 1
        if ok:
            return val
        last = val
        if not retryable(val):
            raise val
        if running == 0 and started[0] < attempts:
            time.sleep(min(0.25, max(0.0, t_end - time.time())))   # nothing in flight: brief pause, try again
            launch()
            running += 1
    raise last if last is not None else requests.Timeout("deadline exceeded")


def trouble(service, within=10.0):
    """True if a connection to this service failed in the last few seconds."""
    return time.time() - _trouble.get(service, 0) < within


def post(service, attempt, url, **kw):
    """POST on the shared connection; later attempts use a fresh connection."""
    s = session(service, fresh=attempt > 0)
    try:
        r = s.post(url, **kw)
    except (requests.ConnectionError, requests.Timeout):
        _trouble[service] = time.time()
        raise
    if attempt > 0 and r.status_code < 500:
        adopt(service, s)
    return r


# -- audio preparation -----------------------------------------------------------

def _frame_rms(pcm, frame):
    n = len(pcm) // frame
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    x = pcm[: n * frame].astype(np.float32).reshape(n, frame)
    return np.sqrt((x * x).mean(axis=1))


def prepare(pcm):
    """
    pcm: 1-D int16 array at 16 kHz.
    Returns the trimmed, levelled int16 array. Raises NoSpeech if it is silent.

    Thresholds follow the recording itself, so a soft voice on a distant mic
    and a normal voice in a loud room are both kept whole. When speech cannot
    be told apart from the background the audio is sent untrimmed: the speech
    engines are far better at that call than an energy gate.
    """
    if pcm is None or len(pcm) < RATE * 0.25:
        raise NoSpeech("too short")
    if not np.any(pcm):
        # All-zero samples = macOS is feeding silence (no microphone permission)
        raise TranscribeError("mic", "microphone returned silence")

    frame = int(RATE * 0.03)
    rms = _frame_rms(pcm, frame)
    floor = float(np.percentile(rms, 10))
    top = float(np.percentile(rms, 98))
    if top < 80.0:
        raise NoSpeech("silence")                 # nothing louder than a quiet room

    out = pcm
    voiced = np.where(rms > max(floor * 2.5, top * 0.06, 40.0))[0]
    if len(voiced) >= 4:                          # ~120 ms of sound standing clear of the background
        pad = int(0.36 / 0.03)
        a = max(0, voiced[0] - pad) * frame
        b = min(len(rms), voiced[-1] + pad + 1) * frame
        out = pcm[a:b]
    elif top < 250.0:
        raise NoSpeech("steady low noise")
    out = out.astype(np.float32)

    # Level quiet recordings (soft voice, far mic) up to a healthy peak.
    peak = float(np.percentile(np.abs(out), 99.9)) or 1.0
    gain = min(40.0, 22000.0 / peak)
    if gain > 1.15:
        out = np.clip(out * gain, -32767, 32767)
    return out.astype(np.int16)


def to_wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _split(pcm):
    """Split very long audio at the quietest point near each boundary."""
    limit = _CHUNK_SECONDS * RATE
    if len(pcm) <= limit:
        return [pcm]
    parts, start = [], 0
    win = 10 * RATE
    frame = int(RATE * 0.05)
    while len(pcm) - start > limit:
        lo = start + limit - win
        seg = pcm[lo: start + limit]
        rms = _frame_rms(seg, frame)
        cut = lo + int(np.argmin(rms)) * frame + frame // 2
        parts.append(pcm[start:cut])
        start = cut
    parts.append(pcm[start:])
    return parts


# -- text hygiene ----------------------------------------------------------------

_HALLUCINATIONS = re.compile(
    r"(thanks? (you )?for watching|thank you for watching|please subscribe|"
    r"like and subscribe|subtitles by|amara\.org|see you in the next video|"
    r"transcribed by|www\.\S+\.(com|org))[\s.!]*$",
    re.I,
)

# Short phrases Whisper invents on background noise. Only dropped when the
# segment is also detached from the speech or low-confidence (see _whisper).
_STOCK = re.compile(r"^(thank you|thanks|bye|bye[- ]bye|you|okay|ok|so)[\s.!,]*$", re.I)


def _strip_loops(text):
    """Remove a passage that the recogniser repeated verbatim (decoder loop)."""
    words = text.split()
    n = len(words)
    if n < 16:
        return text
    key = [re.sub(r"\W", "", w).lower() for w in words]
    for size in range(min(60, n // 2), 7, -1):
        i = 0
        while i + 2 * size <= len(key):
            if key[i:i + size] == key[i + size:i + 2 * size]:
                del key[i + size:i + 2 * size]
                del words[i + size:i + 2 * size]
            else:
                i += 1
    return " ".join(words)


def _clean_raw(text):
    text = (text or "").strip()
    prev = None
    while prev != text:
        prev = text
        text = _HALLUCINATIONS.sub("", text).strip()
    return _strip_loops(text)


def same_words(a, b):
    norm = lambda s: re.sub(r"[^\w\s]", "", s.lower()).split()
    return norm(a) == norm(b)


# -- engines ---------------------------------------------------------------------

def _timeout(seconds):
    return (3, 6 + seconds * 0.4)


def _stagger(seconds):
    return 0.9 + seconds * 0.08


def _deadline(seconds):
    return 9.0 + seconds * 0.5


def retry_after(resp):
    """
    Seconds to leave a rate-limited service alone. Kept short when the server
    does not say: a refused request costs 50 ms and no quota, so probing again
    soon is cheap, while a long guess would sideline a healthy engine.
    """
    try:
        return min(3600.0, max(2.0, float(resp.headers.get("retry-after", 60))))
    except Exception:
        return 60.0


def _whisper_prompt(terms):
    # Whisper treats the prompt as preceding text. A natural sentence biases
    # spelling without being echoed back the way a bare word list is.
    if not terms:
        return None
    return "We discussed " + ", ".join(terms[:40]) + "."


def _whisper(pcm, terms, lang):
    key = config.get_key("groq")
    wav = to_wav(pcm)
    seconds = len(pcm) / RATE
    data = {"model": WHISPER, "temperature": "0", "response_format": "verbose_json"}
    if lang == "en":
        data["language"] = "en"
    elif lang == "hinglish":
        data["language"] = "hi"                # never Urdu script; clean-up writes it in English letters
    prompt = _whisper_prompt(terms)
    if prompt:
        data["prompt"] = prompt

    def call(attempt):
        r = post("groq", attempt, _GROQ_URL,
                 headers={"Authorization": f"Bearer {key}"},
                 files={"file": ("audio.wav", wav, "audio/wav")},
                 data=data, timeout=_timeout(seconds))
        if r.status_code == 429:
            _cooldown[WHISPER] = time.time() + retry_after(r)
        r.raise_for_status()
        return r.json()

    body = hedged(call, _stagger(seconds), _deadline(seconds))

    kept, suspicious = [], False
    segs = body.get("segments") or []
    prev_end = None
    for s in segs:
        nsp = s.get("no_speech_prob", 0.0)
        lp  = s.get("avg_logprob", 0.0)
        cr  = s.get("compression_ratio", 1.0)
        gap = (s.get("start", 0.0) - prev_end) if prev_end is not None else 0.0
        prev_end = s.get("end", 0.0)
        if nsp > 0.6 and lp < -0.8:
            continue                           # decoded from silence/noise
        if _STOCK.match(s.get("text", "").strip()) and (
            (kept and (gap >= 1.0 or lp < -0.3)) or (not kept and nsp > 0.5)
        ):
            continue                           # phantom "Thank you." on noise
        if cr > 2.4 or lp < -1.2:
            suspicious = True                  # looping or guessing
        kept.append(s.get("text", "").strip())
    text = " ".join(t for t in kept if t) if segs else body.get("text", "")
    text = _clean_raw(text)

    # A prompt echo ("We discussed SkyLark, Quillmark.") is not speech.
    if prompt and text.strip(" .").lower() == prompt.strip(" .").lower():
        text = ""
    return text, suspicious


def _deepgram(pcm, terms, lang):
    key = config.get_key("deepgram")
    wav = to_wav(pcm)
    seconds = len(pcm) / RATE
    params = [
        ("model", "nova-3"),
        ("language", "multi" if lang == "hinglish" else "en-IN"),
        ("smart_format", "true"),
        ("punctuate", "true"),
    ]
    params += [("keyterm", t) for t in terms[:50]]

    def call(attempt):
        r = post("deepgram", attempt, _DG_URL, params=params,
                 headers={"Authorization": f"Token {key}", "Content-Type": "audio/wav"},
                 data=wav, timeout=_timeout(seconds))
        if r.status_code == 429:
            _cooldown[DEEPGRAM] = time.time() + retry_after(r)
        r.raise_for_status()
        return r.json()

    body = hedged(call, _stagger(seconds), _deadline(seconds))
    alt = body["results"]["channels"][0]["alternatives"][0]
    return _clean_raw(alt.get("transcript", "")), False


def _engines(lang):
    """Available engines, preferred first."""
    out = []
    if config.get_key("groq"):
        out.append((WHISPER, lambda p, t: _whisper(p, t, lang)))
    if config.get_key("deepgram"):
        out.append((DEEPGRAM, lambda p, t: _deepgram(p, t, lang)))
    if lang == "hinglish":
        out.reverse()                          # nova-3 "multi" handles code-switching
    return out


def _classify(exc):
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        if code in (401, 403):
            return "auth"
        if code == 429:
            return "limit"
        return "error"
    if isinstance(exc, (requests.ConnectionError, requests.Timeout)):
        return "offline"
    return "error"


# How long to wait for the other engine once one has answered.
# A confident answer from the preferred engine is delivered at once. Otherwise:
GRACE_DOUBTFUL  = 0.8      # preferred engine flagged its own text: want a second hearing
GRACE_PREFERRED = 0.6      # only the backup is in: give the preferred engine a moment


def _one(pcm, terms, lang, log):
    """
    Transcribe one chunk with every available engine at once.
    Returns (text, engine, alt) where alt is the other engine's hearing or None.
    """
    now = time.time()
    kinds, live = [], []
    for name, fn in _engines(lang):
        if _cooldown.get(name, 0) > now:
            kinds.append("limit")
        else:
            live.append((name, fn))
    if not live and not kinds:
        raise TranscribeError("auth", "no speech engine configured")

    results = queue.Queue()

    def run(name, fn):
        t0 = time.time()
        try:
            text, suspicious = fn(pcm, terms)
            log(f"stt {name} ok in {time.time() - t0:.2f}s, {len(text.split())} words"
                f"{' (suspicious)' if suspicious else ''}")
            results.put((name, text, suspicious, None))
        except Exception as e:
            kind = _classify(e)
            log(f"stt {name} failed ({kind}) after {time.time() - t0:.2f}s")
            results.put((name, None, False, kind))

    for name, fn in live:
        threading.Thread(target=run, args=(name, fn), daemon=True).start()

    preferred = live[0][0] if live else None
    good, waiting = {}, len(live)
    give_up = None                              # None = block until something usable arrives
    while waiting:
        try:
            left = None if give_up is None else max(0.0, give_up - time.time())
            name, text, suspicious, kind = results.get(timeout=left)
        except queue.Empty:
            break                               # grace period over
        waiting -= 1
        if kind is not None:
            kinds.append(kind)
            continue
        good[name] = (text, suspicious)
        if not text.strip():
            continue
        if name == preferred and not suspicious:
            break                               # confident preferred text: deliver now
        if give_up is None:
            give_up = time.time() + (GRACE_DOUBTFUL if name == preferred else GRACE_PREFERRED)

    usable = {n: v for n, v in good.items() if v[0].strip()}
    if usable:
        order = sorted(usable, key=lambda n: (usable[n][1], n != preferred))
        best = order[0]
        alt = usable[order[1]][0] if len(order) > 1 else None
        if alt is not None and same_words(alt, usable[best][0]):
            alt = None
        if best == DEEPGRAM and any(n == WHISPER for n, _ in live) and WHISPER not in good:
            _trouble["groq"] = time.time()       # Groq is stalling: clean-up should not wait long on it
        return usable[best][0], best, alt
    if good:
        return "", next(iter(good)), None        # the engines heard no words
    for k in ("offline", "limit", "auth"):
        if kinds and all(x == k for x in kinds):
            raise TranscribeError(k)
    raise TranscribeError("offline" if "offline" in kinds else (kinds[-1] if kinds else "error"))


def transcribe(pcm, log=lambda m: None):
    """
    pcm: raw int16 mono 16 kHz recording.
    Returns (text, engine, seconds_of_speech, alt). Raises NoSpeech / TranscribeError.
    """
    pcm = prepare(pcm)
    seconds = len(pcm) / RATE
    terms, _ = config.dictionary()
    lang = config.get("language")

    parts = _split(pcm)
    results, errors = [None] * len(parts), []

    def work(i):
        try:
            results[i] = _one(parts[i], terms, lang, log)
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(1, len(parts))]
    for t in threads:
        t.start()
    work(0)
    for t in threads:
        t.join()
    if errors:
        raise errors[0]
    text = " ".join(r[0] for r in results if r[0])
    engine = results[0][1]
    alt = results[0][2] if len(parts) == 1 else None

    if not text.strip():
        raise NoSpeech("empty transcript")
    return text.strip(), engine, seconds, alt
