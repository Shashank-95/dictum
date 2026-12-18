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
    "आऊँगा": "aaunga", "आऊंगा": "aaunga", "जाऊँगा": "jaunga", "जाऊंगा": "jaunga", "आऊँगी": "aaungi",
    "आऊंगी": "aaungi", "जाऊँगी": "jaungi", "जाऊंगी": "jaungi", "बताऊँगा": "bataunga", "बताऊंगा": "bataunga",
    "जवाब": "jawab", "वापस": "wapas", "वक़्त": "waqt", "वक्त": "waqt", "वाला": "wala", "वाली": "wali", "वाले": "wale",
    "हवा": "hawa", "दवा": "dawa", "पहला": "pehla", "पहली": "pehli", "पहले": "pehle", "ज़िंदगी": "zindagi",
    "जिंदगी": "zindagi", "इंतज़ार": "intezaar", "इंतजार": "intezaar", "ज़रूर": "zaroor", "ज़रूरत": "zaroorat",
    "मुश्किल": "mushkil", "शुक्रिया": "shukriya", "मेहरबानी": "meherbani", "कृपया": "kripya",
    "महत्वपूर्ण": "mahatvapurn", "बहुत": "bahut", "थोड़ा": "thoda", "थोड़ी": "thodi", "ज़्यादा": "zyada", "ज्यादा": "zyada",
}

# English words recognisers often write in Hindi script, back as English.
ENGLISH = {
    "मीटिंग": "meeting", "कैंसल": "cancel", "कैंसिल": "cancel", "प्रेजेंटेशन": "presentation", "प्रेज़ेंटेशन": "presentation",
    "डेडलाइन": "deadline", "क्लाइंट": "client", "ईमेल": "email", "मेल": "mail", "बॉस": "boss", "रिव्यू": "review",
    "डैशबोर्ड": "dashboard", "अपडेट": "update", "बग": "bug", "प्रोडक्शन": "production", "डिप्लॉय": "deploy",
    "कन्वर्ज़न": "conversion", "कन्वर्जन": "conversion", "रेट": "rate", "परसेंट": "percent", "टाइम": "time",
    "रिपोर्ट": "report", "कॉल": "call", "टिकट": "ticket", "बुक": "book", "प्लान": "plan", "पार्टी": "party",
    "सीन": "scene", "सॉल्यूशन": "solution", "फुल": "full", "ऑन": "on", "ऑफ": "off", "टेंशन": "tension",
    "लेट": "late", "ऑफिस": "office", "टीम": "team", "प्रोजेक्ट": "project", "मैनेजर": "manager", "सिंपल": "simple",
    "विंडोज़": "Windows", "विंडोज": "Windows", "बिल्ड": "build", "रिलीज़": "release", "रिलीज": "release", "मैक": "Mac",
    "क्रैश": "crash", "लॉग्स": "logs", "लॉग": "log", "रोलबैक": "rollback", "नंबर": "number", "फोन": "phone",
    "मैसेज": "message", "ओके": "okay", "सॉरी": "sorry", "थैंक्स": "thanks", "थैंक": "thank", "प्लीज़": "please",
    "प्लीज": "please", "सिंक": "sync", "लॉन्च": "launch", "मार्केट": "market", "डाउन": "down", "अप": "up",
    "ऑर्डर": "order", "मिनट": "minute", "मिनिट": "minute", "सेकंड": "second", "घंटा": "ghanta", "डेटा": "data",
    "डाटा": "data", "ऐप": "app", "वेबसाइट": "website", "लिंक": "link", "पासवर्ड": "password", "लैपटॉप": "laptop",
    "मोबाइल": "mobile", "चार्ज": "charge", "बैटरी": "battery", "इंटरनेट": "internet", "वाईफाई": "wifi",
    "ऑनलाइन": "online", "ऑफलाइन": "offline", "बैंक": "bank", "पेमेंट": "payment", "बिल": "bill", "कार्ड": "card",
    "कैश": "cash", "शेयर": "share", "स्टॉक": "stock", "सेल": "sale", "सेल्स": "sales", "टारगेट": "target",
    "बजट": "budget", "डील": "deal", "कस्टमर": "customer", "प्रोडक्ट": "product", "फीचर": "feature", "यूज़र": "user",
    "यूजर": "user", "डिज़ाइन": "design", "डिजाइन": "design", "टेस्ट": "test", "टेस्टिंग": "testing", "डॉक्टर": "doctor",
    "हॉस्पिटल": "hospital", "स्कूल": "school", "कॉलेज": "college", "क्लास": "class", "एग्जाम": "exam",
    "ट्रेन": "train", "फ्लाइट": "flight", "होटल": "hotel", "कैब": "cab", "ऑटो": "auto", "बस": "bas",
    "सर": "sir", "मैडम": "madam", "हैलो": "hello", "हेलो": "hello", "हाय": "hi", "बाय": "bye", "गुड": "good",
    "मॉर्निंग": "morning", "क्वार्टरली": "quarterly", "मंथली": "monthly", "वीकली": "weekly", "नाइट": "night", "वीकेंड": "weekend", "मंडे": "Monday", "ट्यूज़डे": "Tuesday",
    "वेडनेसडे": "Wednesday", "थर्सडे": "Thursday", "फ्राइडे": "Friday", "सैटरडे": "Saturday", "संडे": "Sunday",
    "एक्चुअली": "actually", "बेसिकली": "basically", "सीरियसली": "seriously", "ओबवियसली": "obviously",
    "सो": "so", "बट": "but", "एंड": "and", "डेट": "date", "मैच": "match", "क्रिकेट": "cricket", "गेम": "game",
    "वीडियो": "video", "फोटो": "photo", "मूवी": "movie", "शो": "show", "चैनल": "channel", "ग्रुप": "group",
}

_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai",
           "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
_MATRAS = {"ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
           "ौ": "au", "ॉ": "o", "ॅ": "e"}
_CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
         "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d",
         "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r",
         "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h", "क़": "q", "ख़": "kh", "ग़": "gh",
         "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f", "य़": "y"}
_NUKTA = {"क": "q", "ख": "kh", "ग": "gh", "ज": "z", "ड": "d", "ढ": "dh", "फ": "f"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_HALANT, _NUKTA_SIGN = "्", "़"
_SCRIPT = re.compile(r"[\u0900-\u097F\u0600-\u06FF]")


def has_hindi(text):
    """Hindi (or Urdu) script anywhere in the text."""
    return bool(_SCRIPT.search(text or ""))


def _units(w):
    """
    A word as syllables: [consonants, vowel, vowel is the inherent short a].
    A vowel with no consonant has consonants "". Marks (n, h) attach to the vowel.
    """
    units, i, n = [], 0, len(w)
    cons = ""
    while i < n:
        ch = w[i]
        if ch in _CONS:
            base = _CONS[ch]
            if i + 1 < n and w[i + 1] == _NUKTA_SIGN:
                base = _NUKTA.get(ch, base)
                i += 1
            if base == "v" and cons:
                base = "w"                              # after a consonant: khwahish, dwar, swagat
            cons += base
            nxt = w[i + 1] if i + 1 < n else ""
            if nxt == _HALANT:                          # joins the next consonant
                i += 2
                continue
            if nxt in _MATRAS:
                units.append([cons, _MATRAS[nxt], False])
                i += 2
            else:
                units.append([cons, "a", True])
                i += 1
            cons = ""
            continue
        if ch in _VOWELS:
            v = _VOWELS[ch]
            if units and ch in ("ए", "ई") and units[-1][1]:
                v = "ye" if ch == "ए" else "yi"          # गए gaye, गई gayi
            units.append(["", v, False])
        elif ch in ("ं", "ँ") and units:
            units[-1][1] += "n"
        elif ch == "ः" and units:
            units[-1][1] += "h"
        elif ch in _MATRAS and units:
            units[-1][1] = _MATRAS[ch]
            units[-1][2] = False
        i += 1
    if cons:
        units.append([cons, "", False])
    return units


def _word(w):
    if w in WORDS:
        return WORDS[w]
    if w in ENGLISH:
        return ENGLISH[w]
    units = _units(w)
    # Spoken Hindi drops the short a at the end of a word, and between a vowel
    # and a consonant that carries a vowel (VC_CV): la-ga-ta -> lagta.
    for k in range(len(units) - 1, 0, -1):
        cons, vowel, inherent = units[k]
        if not inherent or len(cons) == 0:
            continue
        single = len(re.findall(r"chh|[kgcjtdpbs]h|[a-z]", cons)) == 1
        if k == len(units) - 1:
            # a final cluster keeps its a only after r or y: mitra, kavya; but khatm, dharm
            if single or not cons.endswith(("r", "y")):
                units[k][1] = ""
            continue
        nxt = units[k + 1]
        prev = units[k - 1][1]
        # ...but not after a nasal vowel, where it is still sounded: zindagi, intazaar
        if single and prev and not prev.endswith("n") and nxt[0] and nxt[1]:
            units[k][1] = ""
    out = []
    for k, (cons, vowel, _inh) in enumerate(units):
        last = k == len(units) - 1
        if last and vowel in ("ee", "een"):
            vowel = vowel.replace("ee", "i")            # final long i: pani, nahi, hotin
        if last and vowel == "oo":
            vowel = "u"                                 # final long u: aalu, jugaadu
        if vowel.endswith("n") and not last and units[k + 1][0][:1] in ("p", "b", "m"):
            vowel = vowel[:-1] + "m"                    # before p, b, m the nasal is m: aarambh, sambandh
        if k == 0 and not cons and vowel == "aa":
            vowel = "aa"                                # aap, aaj
        elif vowel == "aa":
            vowel = "a"
        if last and not vowel and len(re.findall(r"chh|[kgcjtdpbs]h|[a-z]", cons)) == 2 and not cons.endswith(("r", "y", "h")):
            parts = re.findall(r"chh|[kgcjtdpbs]h|[a-z]", cons)
            if parts[0] in ("t", "d", "s", "k", "kh", "g", "n", "l") and parts[1] in ("m", "l", "n", "b", "q", "t", "k"):
                cons = parts[0] + "a" + parts[1]        # khatm -> khatam, qatl -> qatal
        out.append(cons + vowel)
    return "".join(out)


def to_latin(text):
    """Hindi script in `text` written in English letters; everything else left as it is."""
    if not has_hindi(text):
        return text
    text = text.replace("।", ".").replace("॥", ".").translate(_DIGITS)
    out = re.sub(r"[\u0900-\u097F]+", lambda m: _word(m.group(0)), text)
    out = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)
    return out
