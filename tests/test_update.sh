#!/bin/bash
# Checks the update path of the built app (dist/Dictum.app) in a throwaway home folder:
# a properly signed update is used, a tampered or unsigned one is refused, and an
# update that failed to start is set aside. Needs: bash packaging/build.sh
cd "$(dirname "$0")/.."
APP="$PWD/dist/Dictum.app/Contents/MacOS/Dictum"
KEY="$HOME/.dictum-release/update_private.pem"
CODE="app.py audio.py autostart.py cleanup.py config.py controller.py dictionary.py hinglish.py home_logic.py home_page.py home_window.py hotkey.py indicator.py inject.py keychain.py keys.py library.py onboarding.py pill_model.py setup_logic.py setup_page.py transcribe.py updater.py version.py"
T="$(mktemp -d)"; UP="$T/Library/Application Support/Dictum/updates"; mkdir -p "$UP" "$T/src"
cp $CODE "$T/src/"
sed -i '' 's/^VERSION = .*/VERSION = "9.9.9"/' "$T/src/version.py"
(cd "$T/src" && zip -q -X "$UP/dictum-9.9.9.zip" $CODE)
/usr/bin/openssl dgst -sha256 -sign "$KEY" -out "$UP/dictum-9.9.9.sig" "$UP/dictum-9.9.9.zip"
run() { env -i HOME="$T" PATH=/usr/bin:/bin DICTUM_SELFTEST=1 "$APP" 2>&1 | head -1; }
fail=0
check() { if echo "$2" | grep -q "$3"; then echo "PASS $1"; else echo "FAIL $1: $2"; fail=1; fi; }
check "signed update is used"            "$(run)" "Dictum 9.9.9"
rm -f "$UP"/*.starting
printf 'x' >> "$UP/dictum-9.9.9.zip"
check "tampered update is refused"       "$(run)" "Dictum 1\."
(cd "$T/src" && rm -f "$UP/dictum-9.9.9.zip" && zip -q -X "$UP/dictum-9.9.9.zip" $CODE)
rm -f "$UP/dictum-9.9.9.sig"
check "unsigned update is refused"       "$(run)" "Dictum 1\."
/usr/bin/openssl genrsa -out "$T/other.pem" 3072 2>/dev/null
/usr/bin/openssl dgst -sha256 -sign "$T/other.pem" -out "$UP/dictum-9.9.9.sig" "$UP/dictum-9.9.9.zip"
check "update signed by another key is refused" "$(run)" "Dictum 1\."
/usr/bin/openssl dgst -sha256 -sign "$KEY" -out "$UP/dictum-9.9.9.sig" "$UP/dictum-9.9.9.zip"
touch "$UP/dictum-9.9.9.starting"
check "update that failed to start is set aside" "$(run)" "Dictum 1\."
[ -f "$UP/dictum-9.9.9.zip.bad" ] && echo "PASS bad update renamed" || { echo "FAIL bad update not renamed"; fail=1; }
libs="$(env -i HOME="$T" PATH=/usr/bin:/bin DICTUM_SELFTEST=1 DYLD_PRINT_LIBRARIES=1 "$APP" 2>&1 | grep -c -E "/Library/Developer|Xcode\.app|\.venv|/opt/|/usr/local")"
[ "$libs" = 0 ] && echo "PASS nothing loaded from developer tools or the dev environment" || { echo "FAIL $libs libraries loaded from outside"; fail=1; }
rm -rf "$T"; exit $fail
