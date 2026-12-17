"""
Recognising API keys in whatever people copy or paste.

Pure functions, no AppKit, so they are unit-tested directly.

  Groq       gsk_ followed by letters and digits, 56 characters in all
  Deepgram   40 lowercase hexadecimal characters

People paste keys with stray spaces, quotes, "Bearer " in front, inside a
line like GROQ_API_KEY=..., or copy the masked version shown in a key list
("gsk_...a1b2"), which cannot work. find() pulls a real key out of such text;
diagnose() explains, in plain words, why a paste is not a usable key.
"""

import re

GROQ = re.compile(r"gsk_[A-Za-z0-9]{40,64}")
DEEPGRAM = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{40}(?![0-9a-fA-F])")
_MASKED = re.compile(r"(gsk_)?[A-Za-z0-9]*(\.{2,}|…|[*•●]{2,})[A-Za-z0-9]*")
_MAX_LEN = 400            # longer clipboard text is never treated as a key

NAMES = {"groq": "Groq", "deepgram": "Deepgram"}


def find(text):
    """(service, key) for the one key found in text, or None."""
    if not text or len(text) > _MAX_LEN:
        return None
    groq = GROQ.findall(text)
    deep = DEEPGRAM.findall(text)
    if len(groq) == 1 and not deep:
        return "groq", groq[0]
    if len(deep) == 1 and not groq:
        return "deepgram", deep[0]
    return None


def looks_masked(text):
    """True for the shortened form a provider shows in its list of keys."""
    t = (text or "").strip()
    return bool(t) and len(t) < 80 and bool(_MASKED.fullmatch(t)) and not find(t)


def diagnose(service, text):
    """
    Why `text` pasted into the `service` box is not a usable key.
    Returns (kind, message); kind is one of ok, other, masked, short, empty, unknown.
    """
    t = (text or "").strip()
    if not t:
        return "empty", "Paste your key first."
    hit = find(t)
    if hit and hit[0] == service:
        return "ok", ""
    if hit:
        return "other", f"That is a {NAMES[hit[0]]} key. It has been saved in the right place."
    if looks_masked(t):
        return "masked", ("That is the shortened form from the key list. Create a new key and "
                          "copy it from the popup, the only place the full key appears.")
    if service == "groq" and t.startswith("gsk_"):
        return "short", "This key looks cut short. Copy it again with the copy button next to it."
    if service == "deepgram" and re.fullmatch(r"[0-9a-fA-F]{20,39}", t):
        return "short", "This key looks cut short. Copy it again with the copy button next to it."
    if service == "groq":
        return "unknown", "That does not look like a Groq key. Groq keys start with gsk_."
    return "unknown", "That does not look like a Deepgram key. It should be 40 letters and numbers."
