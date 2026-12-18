"""
Hinglish stress test of the writing step, against the real clean-up models
(spends a little Groq free quota). Each case is what a recogniser really
hands over (Hindi script, or mixed scripts) and how a careful translator
would judge the result: which words must appear in English letters, which
English words must stay English, and which give away a translation.

  python tests/hinglish_corpus.py            every case, prints a graded table
  python tests/hinglish_corpus.py <id>...    only those cases

Grading per case:
  script   no Hindi or Urdu script is left
  kept     every listed word is there (any one spelling of each), in order-insensitive form
  english  listed English words stay English
  no-xlate none of the listed translation giveaways appear
  length   about as long as what was said (nothing dropped or added)
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402

_get = config.get
config.get = lambda n: "hinglish" if n == "language" else (True if n == "cleanup" else _get(n))
config.dictionary = lambda: ([], {})            # the test must not depend on anyone's dictionary
import cleanup  # noqa: E402

# id, category, what the recogniser heard, must keep (alternatives with |), English kept, giveaways
CASES = [
    # -- everyday ---------------------------------------------------------------------------
    ("d1", "everyday", "और भाई, कहाँ है तू?", ["aur", "bhai", "kahan|kaha", "hai", "tu"], [], ["where", "brother"]),
    ("d2", "everyday", "मम्मी को बोल देना मैं शाम को लेट आऊँगा।", ["mummy|mummy|mammi", "bol", "dena", "shaam|sham", "late", "aaunga|aunga"], ["late"], ["evening", "tell"]),
    ("d3", "everyday", "खाना खा लिया? नहीं तो जल्दी खा ले, ठंडा हो रहा है।", ["khana", "kha", "liya", "nahi|nahin", "jaldi", "thanda"], [], ["food", "cold", "eat"]),
    ("d4", "everyday", "हाँ", ["haan|han|ha"], [], ["yes"]),
    ("d5", "everyday", "ठीक है", ["theek|thik", "hai"], [], ["okay", "fine"]),
    ("d6", "everyday", "चल ठीक है फिर, कल मिलते हैं।", ["chal", "theek|thik", "kal", "milte"], [], ["tomorrow", "meet"]),
    # -- office Hinglish, English words written in Hindi script -----------------------------------
    ("o1", "office", "कल की मीटिंग कैंसल कर दो, हम फ्राइडे को सिंक करेंगे।", ["kal", "ki", "kar", "do", "hum", "ko", "karenge"], ["meeting", "cancel", "friday", "sync"], ["tomorrow"]),
    ("o2", "office", "प्रेजेंटेशन की डेडलाइन मंडे है, क्लाइंट को ईमेल कर देना।", ["ki", "hai", "ko", "kar", "dena"], ["presentation", "deadline", "monday", "client", "email"], []),
    ("o3", "office", "बॉस ने बोला है कि क्वार्टरली रिव्यू से पहले डैशबोर्ड अपडेट हो जाना चाहिए।", ["ne", "bola", "pehle|pahle", "chahiye"], ["boss", "quarterly", "review", "dashboard", "update"], ["should", "before"]),
    ("o4", "office", "भाई ये बग प्रोडक्शन में क्यों आया? किसने डिप्लॉय किया?", ["bhai", "ye|yeh", "mein|me", "kyun|kyon|kyu", "aaya|aya", "kisne", "kiya"], ["bug", "production", "deploy"], ["why", "who"]),
    ("o5", "office", "जीरो मो की कन्वर्ज़न रेट सत्ताईस परसेंट है।", ["ki", "hai"], ["conversion", "rate"], []),
    # -- formal (shuddh) Hindi ----------------------------------------------------------------------
    ("f1", "formal", "कृपया अपनी अनुमति प्रदान करें ताकि हम आगे की प्रक्रिया आरंभ कर सकें।", ["kripya|kripaya", "apni", "anumati", "pradan|pradaan", "taaki|taki", "prakriya", "aarambh|arambh", "sakein|saken"], [], ["please", "permission", "process", "start"]),
    ("f2", "formal", "यह सुविधा केवल पंजीकृत उपयोगकर्ताओं के लिए उपलब्ध है।", ["yeh|ye|yah", "suvidha", "keval|kewal", "panjikrit", "upyogkartaon|upyogkartaaon|upayogkartaon|upyogkartao|upayogkartao|upyogkartaon", "liye", "uplabdh|upalabdh", "hai"], [], ["facility", "only", "available", "users"]),
    ("f3", "formal", "आपकी प्रतिक्रिया हमारे लिए अत्यंत महत्वपूर्ण है।", ["aapki|apki", "pratikriya", "hamare|humare", "atyant", "mahatvapurn|mahatvapoorn|mahatwapurn", "hai"], [], ["feedback", "important"]),
    ("f4", "formal", "निर्धारित समय सीमा के भीतर आवेदन प्रस्तुत करना आवश्यक है।", ["nirdharit", "samay", "seema|sima", "bheetar|bhitar", "aavedan|avedan", "prastut", "aavashyak|avashyak|aavashyak"], [], ["deadline", "application", "necessary", "submit"]),
    # -- Urdu-heavy Hindustani ---------------------------------------------------------------------
    ("u1", "urdu", "मुझे उम्मीद है कि ये मुमकिन होगा, बस थोड़ा इंतज़ार करना पड़ेगा।", ["mujhe", "ummeed|umeed", "mumkin", "hoga", "bas", "thoda", "intezaar|intezar|intzaar", "padega"], [], ["hope", "possible", "wait"]),
    ("u2", "urdu", "शुक्रिया जनाब, आपकी मेहरबानी है।", ["shukriya", "janab|janaab", "meherbani|mehrbani|meharbani"], [], ["thank", "kindness"]),
    ("u3", "urdu", "ज़िंदगी में ख़्वाहिशें कभी ख़त्म नहीं होतीं।", ["zindagi", "khwahishen|khwaishen|khwahishein", "kabhi", "khatam|khatm", "nahi|nahin", "hoti|hotin"], [], ["life", "wishes", "never"]),
    # -- dialects and regional ---------------------------------------------------------------------
    ("r1", "dialect", "का हाल बा भैया, सब ठीक बा?", ["ka", "haal|hal", "ba", "bhaiya|bhaiyya", "sab", "theek|thik"], [], ["how", "brother"]),
    ("r2", "dialect", "के करै सै तू? घणा टाइम हो गया।", ["ke", "kare|karai|karey|karei", "se|sai|sae|sey", "tu", "ghana|ghanna"], ["time"], ["what are you doing"]),
    ("r3", "dialect", "अरे बाबा, अपुन को टेंशन नहीं लेने का।", ["arre|are", "baba", "apun", "ko", "nahi|nahin", "lene", "ka"], ["tension"], ["worry"]),
    # -- slang and casual chat ---------------------------------------------------------------------
    ("s1", "slang", "भाई क्या सीन है आज रात का? पार्टी का प्लान बना ले।", ["bhai", "kya", "aaj|aj", "raat|rat", "ka", "bana", "le"], ["scene", "party", "plan"], ["tonight"]),
    ("s2", "slang", "यार ये तो एकदम जुगाड़ू सॉल्यूशन है, पर चलेगा।", ["yaar|yar", "ekdam|ekdum", "jugaadu|jugadu", "par", "chalega"], ["solution"], ["hack", "will work"]),
    ("s3", "slang", "ओए होए, क्या बात है! फुल ऑन मस्ती।", ["kya", "baat|bat", "hai", "masti"], ["full"], ["fun"]),
    # -- numbers, money, time, dates ----------------------------------------------------------------
    ("n1", "numbers", "कल साढ़े चार बजे मिलना है, पौने पांच तक पहुंच जाना।", ["kal", "saadhe|sadhe|saade|4:30", "baje", "milna", "paune|pone|4:45", "tak", "pahunch|pohoch|pahuch"], [], ["tomorrow", "half past"]),
    ("n2", "numbers", "उसको पच्चीस हज़ार रुपये भेज दो, और दो लाख बाकी है।", ["usko|use", "bhej", "do", "aur", "baaki|baki", "hai"], [], ["send", "remaining"]),
    ("n3", "numbers", "मेरा नंबर है नौ आठ सात छह पांच चार तीन दो एक शून्य।", ["mera", "hai"], ["number"], []),
    # -- self-corrections, fillers, lists ------------------------------------------------------------
    ("c1", "corrections", "हम मंगलवार को चलेंगे, नहीं नहीं, गुरुवार को चलेंगे।", ["hum", "guruvar|guruwar|thursday", "ko", "chalenge"], [], ["tuesday", "mangalvar|mangalwar"]),
    ("c2", "corrections", "अं, मतलब, वो क्या है ना, मुझे थोड़ा टाइम चाहिए।", ["mujhe", "thoda", "chahiye"], ["time"], []),
    ("c3", "corrections", "तीन काम हैं, पहला रिपोर्ट भेजना, दूसरा क्लाइंट को कॉल करना, तीसरा टिकट बुक करना।", ["kaam|kam", "bhejna", "ko", "karna"], ["report", "client", "call", "ticket", "book"], []),
    # -- things that must be written, not answered ------------------------------------------------------
    ("q1", "not-a-question-to-us", "मुझे बताओ कि भारत की राजधानी क्या है।", ["mujhe", "batao", "ki", "bharat", "rajdhani|raajdhani", "kya", "hai"], [], ["new delhi", "delhi", "capital"]),
    ("q2", "not-a-question-to-us", "इस ईमेल का जवाब लिख दो।", ["is", "ka", "jawab|jawaab", "likh", "do"], ["email"], ["dear", "regards"]),
    # -- mixed scripts as Deepgram returns them -----------------------------------------------------------
    ("m1", "mixed", "यार मैं दस minute में पहुंच रहा हूं, तुम order कर लो.", ["yaar|yar", "main|mai", "mein|me", "pahunch|pohoch|pahuch", "raha", "hoon|hun|hu", "tum", "kar", "lo"], ["minute", "order"], []),
    ("m2", "mixed", "Actually मुझे लगता है we should wait, अभी market down है।", ["mujhe", "lagta", "hai", "abhi"], ["actually", "we", "should", "wait", "market", "down"], []),
    ("m3", "mixed", "Okay so plan ये है कि हम Monday को launch करेंगे।", ["ye|yeh", "hai", "ki", "hum", "ko", "karenge"], ["okay", "plan", "monday", "launch"], []),
    # -- pure English in Hinglish mode must stay English -----------------------------------------------------
    ("e1", "english", "I think we should move the launch to next month.", [], ["think", "should", "move", "launch", "next", "month"], ["agla", "mahina"]),
    ("e2", "english", "Can you send me the updated numbers by tonight?", [], ["send", "updated", "numbers", "tonight"], []),
    # -- long paragraph ----------------------------------------------------------------------------------
    ("l1", "long", "देखो प्लान सिंपल है। हम सोमवार को विंडोज़ बिल्ड रिलीज़ करेंगे, फिर उसी शाम मैक अपडेट भेजेंगे, और पूरे एक दिन क्रैश लॉग्स देखेंगे इससे पहले कि किसी को बताएं। अगर कुछ भी गड़बड़ लगा तो हम तुरंत रोलबैक कर देंगे। मैं एक दिन खोना पसंद करूंगा बजाय भरोसा खोने के।",
     ["dekho", "hai", "hum", "somvar|somwar|somvaar", "karenge", "phir|fir", "shaam|sham", "bhejenge", "poore|pure", "din", "dekhenge", "pehle|pahle", "agar", "gadbad|gadbar", "turant", "pasand", "bharosa", "khone"], ["plan", "simple", "windows", "build", "release", "mac", "update", "crash", "logs", "rollback"], ["trust", "monday"]),
]

_SCRIPT = re.compile(r"[ऀ-ॿ؀-ۿ]")


def _norm(s):
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower().replace("’", "'").replace("'", ""))


def grade(case, out):
    _id, _cat, raw, keep, english, giveaways = case
    words = set(_norm(out).split())
    text = " " + _norm(out) + " "
    problems = []
    if _SCRIPT.search(out):
        problems.append("script left")
    missing = [k for k in keep if not any(alt in words for alt in k.split("|"))]
    if missing:
        problems.append("missing " + ",".join(missing))
    eng = [e for e in english if (" " + e + " ") not in text]
    if eng:
        problems.append("english lost " + ",".join(eng))
    xl = [g for g in giveaways if (" " + g + " ") in text]
    if xl:
        problems.append("translated " + ",".join(xl))
    r, o = len(raw.split()), len(out.split())
    if r >= 4 and not ((0.6 * r if _cat != "corrections" else 0.25 * r) <= o <= 1.5 * r + 3):
        problems.append(f"length {r}->{o}")
    return problems


def main(ids):
    offline = "--offline" in ids
    gap = 0.0 if offline else float(os.environ.get("GAP", "2.2"))   # stay inside Groq's per-minute allowance
    ids = [i for i in ids if not i.startswith("--")]
    if offline:
        config.get_key = lambda n: None                               # no model: the built-in converter alone
    cases = [c for c in CASES if not ids or c[0] in ids]
    bad, times = 0, []
    for case in cases:
        logs = []
        time.sleep(gap)
        t0 = time.time()
        out = cleanup.cleanup(case[2], "", logs.append)
        times.append(time.time() - t0)
        problems = grade(case, out)
        used = next((m for m in logs if "ok in" in m), "LOCAL FALLBACK: " + " / ".join(logs)[-160:])
        bad += bool(problems)
        print(f"{'PASS' if not problems else 'FAIL'} {case[0]:3s} {case[1]:22s} {times[-1]:4.1f}s  {out}")
        if problems:
            print(f"        {'; '.join(problems)}   [{used}]")
    times.sort()
    print(f"\n{len(cases) - bad} of {len(cases)} passed. Median {times[len(times) // 2]:.2f}s, slowest {times[-1]:.2f}s")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
