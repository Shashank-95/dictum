"""
Hindi in English letters, the way people type Hinglish in chat.

The clean-up model does this properly (natural spellings, English loanwords
written as English). This module is the fallback for when that model cannot
be reached, so Hinglish mode never puts Hindi script into anyone's text:

  * the most common words use their usual chat spellings (hai, nahi, kya,
    kahan, mein, hoon, bhi ...)
  * everything else is transliterated letter by letter, dropping the short
    "a" the way spoken Hindi does at the end of a word
  * Hindi full stops become ordinary ones; Hindi digits become 0-9

Nothing here translates: every word stays the word that was said.
"""

import re

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")

# Everyday spellings for the most frequent words.
WORDS = {
    "है": "hai", "हैं": "hain", "था": "tha", "थी": "thi", "थे": "the", "हो": "ho", "हूँ": "hoon", "हूं": "hoon",
    "में": "mein", "मैं": "main", "नहीं": "nahi", "नही": "nahi", "क्या": "kya", "क्यों": "kyun", "कहाँ": "kahan",
    "कहां": "kahan", "कहा": "kaha", "यहाँ": "yahan", "यहां": "yahan", "वहाँ": "wahan", "वहां": "wahan", "कब": "kab",
    "कैसे": "kaise", "कैसा": "kaisa", "कैसी": "kaisi", "कौन": "kaun", "कितना": "kitna", "कितने": "kitne",
    "और": "aur", "या": "ya", "कि": "ki", "की": "ki", "का": "ka", "के": "ke", "को": "ko", "से": "se", "पर": "par",
    "तो": "to", "भी": "bhi", "ही": "hi", "ना": "na", "न": "na", "एक": "ek", "दो": "do", "तीन": "teen",
    "यह": "yeh", "ये": "ye", "वह": "woh", "वो": "wo", "इस": "is", "उस": "us", "इसे": "ise", "उसे": "use",
    "हम": "hum", "तुम": "tum", "आप": "aap", "तू": "tu", "मुझे": "mujhe", "तुझे": "tujhe", "हमें": "humein",
    "मेरा": "mera", "मेरी": "meri", "मेरे": "mere", "तेरा": "tera", "तेरी": "teri", "तेरे": "tere",
    "तुम्हारा": "tumhara", "आपका": "aapka", "आपकी": "aapki", "अपना": "apna", "अपनी": "apni", "अपने": "apne",
    "कर": "kar", "करो": "karo", "करना": "karna", "करेंगे": "karenge", "करूँगा": "karunga", "करूंगा": "karunga",
    "रहा": "raha", "रही": "rahi", "रहे": "rahe", "गया": "gaya", "गई": "gayi", "गए": "gaye", "दिया": "diya",
    "लिया": "liya", "किया": "kiya", "होगा": "hoga", "होगी": "hogi", "चलो": "chalo", "अभी": "abhi", "कल": "kal",
    "आज": "aaj", "बस": "bas", "यार": "yaar", "भाई": "bhai", "अच्छा": "accha", "ठीक": "theek", "सब": "sab",
    "कुछ": "kuch", "बहुत": "bahut", "लेकिन": "lekin", "क्योंकि": "kyunki", "अगर": "agar", "फिर": "phir",
    "पहले": "pehle", "बाद": "baad", "साथ": "saath", "लिए": "liye", "जी": "ji", "हाँ": "haan", "हां": "haan",
    "मत": "mat", "जब": "jab", "तब": "tab", "जो": "jo", "सही": "sahi", "पता": "pata", "दे": "de", "ले": "le",
}

_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai",
           "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
_MATRAS = {"ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
           "ौ": "au", "ॉ": "o", "ॅ": "e"}
_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
         "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d",
         "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r",
         "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h", "क़": "q", "ख़": "kh", "ग़": "gh",
         "ज़": "z", "ड़": "d", "ढ़": "rh", "फ़": "f", "य़": "y"}
_NUKTA = {"क": "q", "ख": "kh", "ग": "gh", "ज": "z", "ड": "d", "ढ": "rh", "फ": "f"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_HALANT, _NUKTA_SIGN = "्", "़"


def has_hindi(text):
    return bool(_DEVANAGARI.search(text or ""))


def _word(w):
    if w in WORDS:
        return WORDS[w]
    out, i, n = [], 0, len(w)
    while i < n:
        ch = w[i]
        if ch in _CONS:
            base = _CONS[ch]
            if i + 1 < n and w[i + 1] == _NUKTA_SIGN:
                base = _NUKTA.get(ch, base)
                i += 1
            nxt = w[i + 1] if i + 1 < n else ""
            if nxt == _HALANT:
                out.append(base)
                i += 2
                continue
            if nxt in _MATRAS:
                out.append(base + _MATRAS[nxt])
                i += 2
                continue
            # the short "a" every consonant carries: dropped at the end of a word
            last = i + 1 >= n or not ("ऀ" <= w[i + 1] <= "ॿ")
            out.append(base if last and len(out) > 0 else base + "a")
            i += 1
            continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in ("ं", "ँ"):
            out.append("n")
        elif ch == "ः":
            out.append("h")
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
        elif ch != _HALANT:
            out.append(ch)
        i += 1
    return "".join(out)


def to_latin(text):
    """Hindi script in `text` written in English letters; everything else left as it is."""
    if not has_hindi(text):
        return text
    text = text.replace("।", ".").replace("॥", ".").translate(_DIGITS)
    out = re.sub(r"[ऀ-ॿ]+", lambda m: _word(m.group(0)), text)
    return out[:1].upper() + out[1:] if out[:1].islower() else out
