import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, cleanup, transcribe
T = ["SkyLark", "Quillmark", "NovaPay"]
checks = [
 ("split brand joined", cleanup.apply_dictionary("the sky lark and quillmark teams, also Skylark and nova pay", T, {}), "the SkyLark and Quillmark teams, also SkyLark and NovaPay"),
 ("explicit replacement", cleanup.apply_dictionary("ask quil mart", T, {"quil mart": "Quillmark"}), "ask Quillmark"),
 ("no false insert", cleanup.apply_dictionary("a lark in the sky with a quill", T, {}), "a lark in the sky with a quill"),
 ("offline cleaner", cleanup.basic_clean("um so I I think the the sky lark app uh works", T), "So I think the SkyLark app works"),
 ("loop stripped", transcribe._strip_loops("we should invite Rahul too the budget is fifteen thousand rupees send it now " * 2 + "ok").split().count("Rahul"), 1),
 ("stock tail stripped", transcribe._clean_raw("Send the report by Friday. Thanks for watching!"), "Send the report by Friday."),
 ("guard rejects summary", cleanup._plausible("word " * 100, "short summary here"), False),
 ("guard accepts cleanup", cleanup._plausible("word " * 100, "word " * 80), True),
 ("long text sectioned", len(cleanup._sections("This is a sentence of seven words here. " * 150)) > 2, True),
]
def raises(fn, exc):
    try: fn(); return False
    except exc: return True
rng = np.random.default_rng(0)
sil = rng.normal(0, 20, 16000 * 3).astype(np.int16)
sp = (np.sin(np.arange(16000 * 2) / 8.0) * 900).astype(np.int16)
checks += [
 ("silence is NoSpeech", raises(lambda: transcribe.prepare(sil), transcribe.NoSpeech), True),
 ("dead mic detected", raises(lambda: transcribe.prepare(np.zeros(16000, dtype=np.int16)), transcribe.TranscribeError), True),
 ("silence trimmed", abs(len(transcribe.prepare(np.concatenate([sil, sp, sil]))) / 16000 - 2.6) < 0.2, True),
 ("quiet voice levelled", int(np.abs(transcribe.prepare(np.concatenate([sil, sp, sil]))).max()) > 6000, True),
 ("20 min split under limit", max(len(p) for p in transcribe._split(np.zeros(16000 * 1200, dtype=np.int16))) <= transcribe._CHUNK_SECONDS * 16000, True),
]
import config, hinglish
def offline_in(lang, text):
    """Clean-up with no model reachable, in the given language mode."""
    get, key = config.get, config.get_key
    config.get = lambda n: lang if n == "language" else get(n)
    config.get_key = lambda n: None
    try: return cleanup.cleanup(text, "", lambda m: None)
    finally: config.get, config.get_key = get, key
checks += [
 ("hinglish: common words", hinglish.to_latin("और भाई, कहाँ है तू?"), "Aur bhai, kahan hai tu?"),
 ("hinglish: English words left alone", hinglish.to_latin("यार मैं दस minute में पहुंच रहा हूं।"), "Yaar main das minute mein pahunch raha hoon."),
 ("hinglish: Hindi digits", hinglish.to_latin("१० बजे"), "10 baje"),
 ("hinglish: English text unchanged", hinglish.to_latin("Send the Q3 deck."), "Send the Q3 deck."),
 ("hinglish offline: no Hindi script left", hinglish.has_hindi(offline_in("hinglish", "कल की मीटिंग कैंसल कर दो")), False),
 ("english mode offline: text untouched", offline_in("en", "Kal ki meeting cancel kar do"), "Kal ki meeting cancel kar do"),
 ("guard: Hindi in, English letters out", cleanup._plausible("कल की मीटिंग कैंसल कर दो", "Kal ki meeting cancel kar do.", "", True), True),
 ("guard: Hindi script left over is refused", cleanup._plausible("कल की मीटिंग कैंसल कर दो", "कल की meeting cancel कर दो", "", True), False),
 ("guard: a translation that shrinks is refused", cleanup._plausible("मुझे लगता है कि हमें लॉन्च अगले महीने तक टाल देना चाहिए क्योंकि अभी काम बाकी है और टीम थकी हुई है और क्लाइंट भी तैयार नहीं है और बजट भी नहीं है", "Delay it.", "", True), False),
]
bad = 0
for name, got, want in checks:
    ok = got == want; bad += not ok
    print("PASS" if ok else "FAIL", name, "" if ok else f"got {got!r} want {want!r}")
sys.exit(bad)
