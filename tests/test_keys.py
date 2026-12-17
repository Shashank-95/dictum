"""Key recognition: python tests/test_keys.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import keys

G = "gsk_" + "Ab3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY3zA5bC7dE9fG1hJ3"[:52]
D = "0123456789abcdef0123456789abcdef01234567"
checks = [
    ("plain groq", keys.find(G), ("groq", G)),
    ("plain deepgram", keys.find(D), ("deepgram", D)),
    ("spaces and newline", keys.find("  " + G + "\n"), ("groq", G)),
    ("quoted", keys.find('"' + G + '"'), ("groq", G)),
    ("bearer prefix", keys.find("Bearer " + G), ("groq", G)),
    ("env line", keys.find("GROQ_API_KEY=" + G), ("groq", G)),
    ("deepgram token prefix", keys.find("Token " + D), ("deepgram", D)),
    ("two keys is ambiguous", keys.find(G + " " + D), None),
    ("long text ignored", keys.find("x" * 500 + G), None),
    ("ordinary text", keys.find("Send the Q3 deck to Aarav"), None),
    ("git sha with upper hex not deepgram", keys.find(D.upper()), None),
    ("41 hex not deepgram", keys.find(D + "a"), None),
    ("masked groq list entry", keys.looks_masked("gsk_...a1B2"), True),
    ("masked with dots", keys.looks_masked("gsk_••••a1B2"), True),
    ("full key not masked", keys.looks_masked(G), False),
    ("diagnose ok", keys.diagnose("groq", G)[0], "ok"),
    ("diagnose wrong box", keys.diagnose("groq", D)[0], "other"),
    ("diagnose masked", keys.diagnose("groq", "gsk_...a1B2")[0], "masked"),
    ("diagnose short groq", keys.diagnose("groq", G[:30])[0], "short"),
    ("diagnose short deepgram", keys.diagnose("deepgram", D[:30])[0], "short"),
    ("diagnose empty", keys.diagnose("deepgram", "  ")[0], "empty"),
    ("diagnose junk", keys.diagnose("groq", "hello")[0], "unknown"),
]
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print("PASS" if ok else "FAIL", name, "" if ok else f"got {got!r} want {want!r}")
for service in ("groq", "deepgram"):
    for kind in ("masked", "short", "unknown", "other"):
        msg = keys.diagnose(service, {"masked": "gsk_...a1B2", "short": (G if service == "groq" else D)[:30],
                                      "unknown": "hello", "other": D if service == "groq" else G}[kind])[1]
        assert "—" not in msg and "–" not in msg
sys.exit(bad)
