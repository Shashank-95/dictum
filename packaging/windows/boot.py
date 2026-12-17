"""
First code to run inside Dictum.exe. It is frozen into the executable and
never changes between updates.

It picks the app code to run, exactly as the Mac boot loader does:

  1. the newest update in %APPDATA%\\Dictum\\updates (dictum-win-X.zip) that is
     newer than the bundled code AND carries a valid signature from the
     publisher's key (update_key.pem, next to the program)
  2. otherwise the code installed with the app (the "app" folder)

An update that fails to start is set aside and the previous code runs instead,
so a bad update can never lock anyone out.

Signatures are RSA PKCS#1 v1.5 with SHA-256 (what `openssl dgst -sha256
-sign` makes), checked here in plain Python so nothing else is needed.
"""

import base64
import hashlib
import os
import re
import runpy
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
UPDATES = os.path.join(APPDATA, "Dictum", "updates")
KEY = os.path.join(HERE, "update_key.pem")
BUNDLED = os.path.join(HERE, "app")
PREFIX = "dictum-win-"
_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


# -- RSA signature check -----------------------------------------------------------------

def _der(data, i):
    """(tag, content start, content end) of the DER element at i."""
    tag, n = data[i], data[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(data[i:i + k], "big")
        i += k
    return tag, i, i + n


def public_key(pem):
    """(n, e) from a PEM 'PUBLIC KEY' (SubjectPublicKeyInfo) block."""
    body = re.search(r"-----BEGIN PUBLIC KEY-----(.*?)-----END PUBLIC KEY-----", pem, re.S)
    der = base64.b64decode("".join(body.group(1).split()))
    _, s, _ = _der(der, 0)                    # SubjectPublicKeyInfo
    _, a, a_end = _der(der, s)                # AlgorithmIdentifier: skip
    tag, b, b_end = _der(der, a_end)          # BIT STRING
    if tag != 0x03:
        raise ValueError("not an RSA public key")
    rsa = der[b + 1:b_end]                    # skip the unused-bits byte
    _, r, _ = _der(rsa, 0)                    # RSAPublicKey SEQUENCE
    _, n0, n1 = _der(rsa, r)
    _, e0, e1 = _der(rsa, n1)
    return int.from_bytes(rsa[n0:n1], "big"), int.from_bytes(rsa[e0:e1], "big")


def verify(data, signature, key):
    n, e = key
    k = (n.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    em = pow(int.from_bytes(signature, "big"), e, n).to_bytes(k, "big")
    expected = _SHA256_PREFIX + hashlib.sha256(data).digest()
    pad = k - len(expected) - 3
    return pad >= 8 and em == b"\x00\x01" + b"\xff" * pad + b"\x00" + expected


def signed(path, key):
    sig = path[:-4] + ".sig"
    try:
        with open(path, "rb") as f:
            data = f.read()
        with open(sig, "rb") as f:
            return verify(data, f.read(), key)
    except OSError:
        return False


# -- choosing the code ------------------------------------------------------------------

def parse(v):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def bundled_version(bundled=BUNDLED):
    scope = {}
    with open(os.path.join(bundled, "version.py"), encoding="utf-8") as f:
        exec(f.read(), scope)
    return scope["VERSION"]


def pick(updates=UPDATES, bundled=BUNDLED, key_path=KEY):
    """Returns (path to put on sys.path, version, marker file or None)."""
    base = bundled_version(bundled)
    try:
        with open(key_path, encoding="ascii") as f:
            key = public_key(f.read())
    except Exception:
        key = None
    found = []
    try:
        for name in os.listdir(updates):
            m = re.match("^" + re.escape(PREFIX) + r"(\d+(?:\.\d+)*)\.zip$", name)
            if m and parse(m.group(1)) > parse(base):
                found.append((parse(m.group(1)), m.group(1), os.path.join(updates, name)))
    except OSError:
        pass
    for _, version, path in sorted(found, reverse=True):
        marker = path[:-4] + ".starting"
        if os.path.exists(marker):
            # It was started before and never reported ready: a bad update.
            for p in (path, path[:-4] + ".sig", marker):
                try:
                    os.replace(p, p + ".bad")
                except OSError:
                    pass
            continue
        try:
            ok = key is not None and signed(path, key) and "win/main.py" in zipfile.ZipFile(path).namelist()
        except Exception:
            ok = False
        if ok:
            return path, version, marker
    return bundled, base, None


def main():
    path, _version, marker = pick()
    if marker:
        try:
            open(marker, "w").close()
        except OSError:
            pass
    os.environ["DICTUM_STARTING_MARKER"] = marker or ""
    sys.path.insert(0, path)
    runpy.run_module("win.main", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
