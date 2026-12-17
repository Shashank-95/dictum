"""
Accuracy on real services, on a corpus with known ground truth.

  python tests/corpus.py build            synthesise the clips (macOS `say`)
  python tests/corpus.py run [filter]     score every clip (uses the free quota:
                                          about one Whisper request per clip)

Clips cover: Indian, US and UK voices; fast speech; a public place (other
people talking plus hiss) at several loudness ratios; brand names; numbers;
a quiet and a clipping microphone; one-word replies; long pauses; noise with
no speech; 3 and 9 minute dictations; and the real recordings in
the fixtures folder in the app data directory. Each engine is scored separately as word error rate.
"""
import os
import re
import subprocess
import sys
import threading
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np

import cleanup
import config
import transcribe

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")
RATE = 16000
PACE = 9.0

TEAMS = ["The design team", "The finance team", "Our support group", "The sales team",
         "The data team", "The content team", "The legal team", "The product team",
         "The marketing team", "The hiring team"]
TASKS = ["will share the first draft of the report", "wants to review the new pricing page",
         "has asked for a short call about the budget", "is waiting for approval on the contract",
         "plans to finish the customer survey", "needs more time to test the mobile app",
         "will send the weekly summary", "has to update the launch checklist",
         "is preparing slides for the board meeting"]
WHEN = ["before lunch on Monday", "by Tuesday evening", "early on Wednesday morning",
        "after the Thursday review", "by the end of Friday", "some time next week",
        "before the end of the month", "later this afternoon", "first thing tomorrow"]


def passage(n):
    out = []
    for i in range(n):
        out.append(f"{TEAMS[i % 10]} {TASKS[(i * 2 + i // 10) % 9]} {WHEN[(i * 4 + i // 9) % 9]}.")
    return " ".join(out)


# name, voice, words per minute, spoken text, reference text (None = same), effect
CLIPS = [
 ("plain_aman", "Aman", 175, "Can you send me the updated retention dashboard before the afternoon review? I want to check the numbers for the last few weeks.", None, None),
 ("plain_rishi", "Rishi", 180, "I spoke to the design team this morning and they will share the new onboarding screens by Thursday evening.", None, None),
 ("plain_tara", "Tara", 175, "Please remind me to call the bank tomorrow morning about the home loan paperwork.", None, None),
 ("plain_us", "Samantha", 180, "The quarterly results were better than expected, so we are increasing the marketing budget for the next quarter.", None, None),
 ("fast_aman", "Aman", 300, "Okay so quickly, the build is failing on staging because the config file is missing, I have asked Rohit to fix it and we should be good in an hour.", None, None),
 ("fast_rishi", "Rishi", 320, "I need the final list of players, the venue details and the ticket prices for the weekend match as soon as possible.", None, None),
 ("fast_tara", "Tara", 300, "Tell the vendor that the invoice amount is wrong and ask them to send a corrected copy before the end of the day.", None, None),
 ("public_15db", "Aman", 185, "We should launch the referral program next month and track how many new users come from each invite.", None, ("babble", 15)),
 ("public_10db", "Aman", 185, "The traffic from search dropped last week, so I want the content team to review the top pages.", None, ("babble", 10)),
 ("public_5db", "Rishi", 185, "Book a table for dinner tonight and send everyone the location.", None, ("babble", 5)),
 ("public_0db", "Aman", 185, "My flight lands early in the morning, so schedule the client meeting after lunch.", None, ("babble", 0)),
 ("public_fast", "Rishi", 290, "Push the release to Friday, inform the support team, and update the changelog before you leave today.", None, ("babble", 10)),
 ("brand_aman", "Aman", 180, "The Sky Lark daily active users crossed our target during the final, and Quill mark sent most of the traffic.", "The SkyLark daily active users crossed our target during the final, and Quillmark sent most of the traffic.", None),
 ("brand_fast", "Tara", 280, "Share the Quill mark article on the Sky Lark home page and check the click through rate tomorrow.", "Share the Quillmark article on the SkyLark home page and check the click through rate tomorrow.", None),
 ("numbers", "Samantha", 175, "The total comes to one thousand two hundred and fifty rupees, and the meeting is on the fourteenth of January at four thirty.", None, None),
 ("quiet_mic", "Aman", 180, "I will be working from home tomorrow, so let us do the review on a call.", None, ("gain", 0.02)),
 ("clipping_mic", "Rishi", 180, "Please approve the leave request for next Wednesday and Thursday.", None, ("gain", 8.0)),
 ("one_word", "Aman", 175, "Yes.", None, None),
 ("thank_you", "Tara", 175, "Thank you.", None, None),
 ("short_reply", "Rishi", 180, "Sounds good, thanks.", None, None),
 ("silence_around", "Aman", 180, "Add milk, eggs and bread to the shopping list.", None, ("pad", (5, 8))),
 ("long_pause", "Tara", 175, "Start the email with a greeting. [[slnc 5000]] Then ask for the signed contract by Friday.", "Start the email with a greeting. Then ask for the signed contract by Friday.", None),
 ("noise_only", None, 0, "", "", ("noise", 6)),
 ("three_minutes", "Aman", 185, passage(32), None, None),
 ("nine_minutes", "Rishi", 190, passage(100), None, None),
 ("fix_correction", "Aman", 180, "Hey, let's meet tomorrow. No no, let's meet on Wednesday.", "Hey, let's meet on Wednesday.", None),
 ("fix_stutter", "Rishi", 180, "Um, so I, I think we should, we should move the launch to, uh, next month.", "So I think we should move the launch to next month.", None),
 ("fix_list", "Tara", 175, "Three things for tomorrow. First, finish the deck. Second, call the vendor. Third, book flights to Mumbai.", None, None),
]
SEMANTIC = {
 "fix_correction": (["Hey", "Wednesday"], ["tomorrow"]),
 "fix_stutter": (["launch", "next month"], ["Um", "uh", "I, I", "we should, we should"]),
 "fix_list": (["1.", "2.", "3.", "deck", "vendor", "Mumbai"], ["First", "Second", "Third"]),
 "brand_aman": (["SkyLark", "Quillmark"], []),
 "brand_fast": (["SkyLark", "Quillmark"], []),
 "numbers": (["1,250", "14", "4:30"], []),
}


def say(voice, rate, text, path):
    subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", path,
                    "--data-format=LEI16@16000", text], check=True)


def read(path):
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def write(path, pcm):
    with open(path, "wb") as f:
        f.write(transcribe.to_wav(pcm.astype(np.int16)))


def rms_active(x):
    x = x.astype(np.float32)
    fr = x[: len(x) // 480 * 480].reshape(-1, 480)
    e = np.sqrt((fr ** 2).mean(axis=1))
    return float(e[e > e.max() * 0.1].mean())


def babble(n):
    """Other people talking nearby, plus room hiss."""
    lines = [("Daniel", "And then she said the train was late again so we just walked all the way to the station and waited there for nearly an hour before anyone told us anything."),
             ("Samantha", "I honestly think the second one was better, the colour is nicer and it is cheaper, but you should decide because you are the one who has to use it every single day."),
             ("Tara", "Have you eaten yet, there is a new place around the corner that does really good coffee and sandwiches, we could go there after this if you have time."),
             ("Rishi", "No no, the match starts at seven thirty, I already checked, so we have enough time to pick up the tickets and find parking before the gates open.")]
    mix = np.zeros(n, dtype=np.float32)
    for i, (voice, text) in enumerate(lines):
        p = os.path.join(DIR, f"_babble{i}.wav")
        if not os.path.exists(p):
            say(voice, 190, text, p)
        b = read(p).astype(np.float32)
        b = np.tile(b, n // len(b) + 2)[i * 9000: i * 9000 + n]
        mix += b / (rms_active(b) or 1.0)
    rng = np.random.default_rng(4)
    hiss = np.cumsum(rng.normal(0, 1, n))
    hiss -= np.convolve(hiss, np.ones(400) / 400, mode="same")
    mix = mix / (np.sqrt((mix ** 2).mean()) or 1.0) + 0.5 * hiss / (hiss.std() or 1.0)
    return mix / np.sqrt((mix ** 2).mean())


def build():
    os.makedirs(DIR, exist_ok=True)
    for name, voice, rate, text, _ref, fx in CLIPS:
        path = os.path.join(DIR, name + ".wav")
        if os.path.exists(path):
            continue
        if voice:
            say(voice, rate, text, path)
            x = read(path).astype(np.float32)
        else:
            x = np.zeros(RATE * fx[1], dtype=np.float32)
        room = np.random.default_rng(2).normal(0, 12, len(x))          # a real mic is never digital silence
        if fx and fx[0] == "babble":
            x = x + babble(len(x)) * rms_active(x) / (10 ** (fx[1] / 20.0))
        elif fx and fx[0] == "gain":
            x = x * fx[1]
        elif fx and fx[0] == "pad":
            x = np.concatenate([np.zeros(RATE * fx[1][0]), x, np.zeros(RATE * fx[1][1])])
            room = np.random.default_rng(2).normal(0, 12, len(x))
        elif fx and fx[0] == "noise":
            x = babble(len(x)) * 60 + np.random.default_rng(3).normal(0, 90, len(x))
        write(path, np.clip(x + room, -32767, 32767))
        print("built", name, f"{len(x) / RATE:.0f}s")


# -- scoring ---------------------------------------------------------------------

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_SAME = {"ok": "okay", "let's": "let us", "i've": "i have", "we're": "we are", "it's": "it is",
         "click-through": "click through", "clickthrough": "click through", "sign-off": "sign off",
         "stand-up": "stand up", "standup": "stand up"}


def _num(m):
    n = int(m.group())
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10 - 2] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    return m.group()


def norm(s):
    s = s.lower().replace("’", "'")
    for a, b in _SAME.items():
        s = re.sub(r"(?<![\w'])" + re.escape(a) + r"(?![\w'])", b, s)
    s = re.sub(r"\d+", _num, s)
    return re.sub(r"[^\w\s']", " ", s).replace("'", "").split()


def wer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    if not r:
        return 0.0 if not h else 1.0
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / len(r)


calls = {"groq": 0, "deepgram": 0}
_post = transcribe.post


def counting_post(service, attempt, url, **kw):
    calls[service] += 1
    return _post(service, attempt, url, **kw)


transcribe.post = counting_post


def hear(pcm, terms):
    """Both engines on the same prepared audio. Returns {engine: (text, seconds)}."""
    out = {}

    def one(name, fn):
        t0 = time.time()
        try:
            text = " ".join(fn(part, terms, "en")[0] for part in transcribe._split(pcm))
        except Exception as e:
            text = f"<{type(e).__name__}: {str(e)[:60]}>"
        out[name] = (text, time.time() - t0)

    ts = [threading.Thread(target=one, args=a) for a in
          (("whisper", transcribe._whisper), ("deepgram", transcribe._deepgram))]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return out


TERMS = ["SkyLark", "Quillmark"]        # a fixed vocabulary, so results do not depend on yours


def run(only=""):
    terms = TERMS
    rows, sem_bad = [], 0
    extra = []
    fx_dir = os.path.join(config.CONFIG_DIR, "fixtures")
    for f in sorted(os.listdir(fx_dir)) if os.path.isdir(fx_dir) else []:
        if f.endswith(".wav"):
            extra.append(("real_" + f[:-4].replace("real_", ""), os.path.join(fx_dir, f)))
    items = [(c[0], os.path.join(DIR, c[0] + ".wav"), c[4] if c[4] is not None else c[3]) for c in CLIPS]
    items += [(n, p, "Hey, let's meet tomorrow. No, no, let's meet on Wednesday.") for n, p in extra]
    transcribe.warm()
    time.sleep(1.0)
    for name, path, ref in items:
        if only not in name:
            continue
        raw = read(path)
        time.sleep(PACE)                       # Groq's free tier allows about 20 requests a minute
        try:
            pcm = transcribe.prepare(raw)
        except transcribe.NoSpeech:
            print(f"{name:15s} | no speech detected locally (no request sent) | {'PASS' if not ref else 'FAIL'}")
            rows.append((name, 0, 0, 0, 0, len(raw) / RATE))
            continue
        heard = hear(pcm, terms)
        (wt, ws), (dt, ds) = heard["whisper"], heard["deepgram"]
        target = ref if name not in ("fix_correction", "fix_stutter") else next(c[3] for c in CLIPS if c[0] == name)
        ww, dw = wer(target, wt), wer(target, dt)
        line = f"{name:15s} | {len(raw) / RATE:5.0f}s | whisper {ww * 100:5.1f}% {ws:5.2f}s | deepgram {dw * 100:5.1f}% {ds:5.2f}s"
        if name in SEMANTIC or name.startswith("real_"):
            t0 = time.time()
            final = cleanup.cleanup(wt, "", lambda m: None, None if transcribe.same_words(wt, dt) else dt)
            must, mustnot = SEMANTIC.get(name, (["Wednesday"], ["tomorrow"]))
            miss = [m for m in must if m.lower() not in final.lower()]
            bad = [m for m in mustnot if m.lower() in final.lower()]
            sem_bad += bool(miss or bad)
            line += f" | clean-up {time.time() - t0:.2f}s {'PASS' if not (miss or bad) else 'FAIL'} {final!r}"
            if miss or bad:
                line += f" missing={miss} unwanted={bad}"
        print(line, flush=True)
        if ww > 0.08 or dw > 0.08 or len(target) < 30:
            print(f"{'':15s}   whisper : {wt[:300]!r}")
            print(f"{'':15s}   deepgram: {dt[:300]!r}")
        rows.append((name, ww, ws, dw, ds, len(raw) / RATE))
    scored = [r for r in rows if r[0] not in ("noise_only",)]
    if scored:
        n = len(scored)
        print(f"\n{n} clips | whisper mean WER {100 * sum(r[1] for r in scored) / n:.1f}%, median latency "
              f"{sorted(r[2] for r in scored)[n // 2]:.2f}s | deepgram mean WER {100 * sum(r[3] for r in scored) / n:.1f}%, "
              f"median latency {sorted(r[4] for r in scored)[n // 2]:.2f}s")
        print(f"clean-up checks failed: {sem_bad} | requests sent: {calls}")


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build()
    else:
        run(sys.argv[2] if len(sys.argv) > 2 else "")
