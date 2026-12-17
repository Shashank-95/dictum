"""
Windows unit checks (run on Windows): key storage, open at login, the boot
loader's choice of code and signature check, the hotkey table, the setup page.

  python tests/windows/test_win_unit.py
"""
import os
import sys
import tempfile
import zipfile

HOME = tempfile.mkdtemp(prefix="dictum-unit-")
os.environ["APPDATA"] = HOME
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import importlib.util

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import autostart
import keychain
import setup_page
from win import hooks

results = []


def check(name, ok):
    results.append((name, bool(ok)))


# -- Credential Manager -------------------------------------------------------------------
keychain.SERVICE = "DictumSelfTest"
check("credential stored and read back", keychain.put("probe", "abc_123-XYZ.9") and keychain.get("probe") == "abc_123-XYZ.9")
check("credential replaced", keychain.put("probe", "second_value") and keychain.get("probe") == "second_value")
check("unsafe value refused", not keychain.put("probe", "a b; rm"))
keychain.delete("probe")
check("credential deleted", keychain.get("probe") is None)
keychain.SERVICE = "Dictum"

# -- open at login ------------------------------------------------------------------------
fake = os.path.join(HOME, "Programs", "Dictum", "Dictum.exe")
before = autostart.enabled(fake)
check("open at login turned on", autostart.set_enabled(fake, True) and autostart.enabled(fake))
check("another path does not count", not autostart.enabled(fake + "x"))
check("open at login turned off", autostart.set_enabled(fake, False) and not autostart.enabled(fake))
check("left as found", autostart.enabled(fake) == before)

# -- hotkey table --------------------------------------------------------------------------
check("three hotkeys, left Alt first", list(hooks.KEYS)[0] == "left_alt" and len(hooks.KEYS) == 3)

# -- setup page ----------------------------------------------------------------------------
page = setup_page.build("win")
check("setup page has four steps", page.count('<section data-step="') == 4)
check("setup page has no Mac wording", not any(w in page for w in ("Keychain", "macOS", "System Settings")))

# -- boot loader ----------------------------------------------------------------------------
spec = importlib.util.spec_from_file_location("boot", os.path.join(ROOT, "packaging", "windows", "boot.py"))
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)

priv = rsa.generate_private_key(public_exponent=65537, key_size=3072)
pem = priv.public_key().public_bytes(serialization.Encoding.PEM,
                                     serialization.PublicFormat.SubjectPublicKeyInfo).decode()
other = rsa.generate_private_key(public_exponent=65537, key_size=3072)
key_path = os.path.join(HOME, "key.pem")
open(key_path, "w").write(pem)
check("real Dictum key parses", boot.public_key(open(os.path.join(ROOT, "packaging", "update_key.pem")).read())[0]
      .bit_length() == 3072)

bundled = os.path.join(HOME, "app")
os.makedirs(bundled)
open(os.path.join(bundled, "version.py"), "w").write('VERSION = "1.0.1"\n')
updates = os.path.join(HOME, "updates")
os.makedirs(updates)


def make_update(version, signer=priv, tamper=False, sign=True):
    path = os.path.join(updates, f"dictum-win-{version}.zip")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("version.py", f'VERSION = "{version}"\n')
        z.writestr("win/main.py", "")
    data = open(path, "rb").read()
    if sign:
        sig = signer.sign(data, padding.PKCS1v15(), hashes.SHA256())
        open(path[:-4] + ".sig", "wb").write(sig)
    if tamper:
        open(path, "ab").write(b"x")
    return path


def pick():
    return boot.pick(updates, bundled, key_path)


check("no updates: bundled code", pick()[1] == "1.0.1")
make_update("1.0.0")
check("older update ignored", pick()[1] == "1.0.1")
make_update("1.0.2", sign=False)
check("unsigned update refused", pick()[1] == "1.0.1")
make_update("1.0.3", signer=other)
check("update signed by another key refused", pick()[1] == "1.0.1")
make_update("1.0.4", tamper=True)
check("tampered update refused", pick()[1] == "1.0.1")
good = make_update("1.0.5")
path, version, marker = pick()
check("signed newer update used", version == "1.0.5" and path == good)
open(marker, "w").close()
check("update that never started is set aside", pick()[1] == "1.0.1" and os.path.exists(good + ".bad"))
check("missing key refuses every update", boot.pick(updates, bundled, os.path.join(HOME, "none.pem"))[1] == "1.0.1")

bad = 0
for name, ok in results:
    bad += not ok
    print("PASS" if ok else "FAIL", name)
sys.exit(1 if bad else 0)
