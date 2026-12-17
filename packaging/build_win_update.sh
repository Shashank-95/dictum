#!/bin/bash
# Builds the signed code update for copies of Dictum for Windows already
# installed. Runs on the Mac, where the private update key lives; the key never
# goes to GitHub or the website.
#
#   dist/updates/dictum-win-X.Y.Z.zip   shared code + the win package
#   dist/updates/dictum-win-X.Y.Z.sig   signature (checked by packaging/windows/boot.py)
#   dist/updates/latest-win.json        what installed Windows copies poll
set -euo pipefail
cd "$(dirname "$0")/.."
PY="$PWD/.venv/bin/python"
KEY="$HOME/.dictum-release/update_private.pem"
VERSION="$($PY -c 'from version import VERSION; print(VERSION)')"
mkdir -p dist/updates
ZIP="dist/updates/dictum-win-$VERSION.zip"
rm -f "$ZIP"
zip -q -X "$ZIP" $($PY packaging/windows/files.py)
/usr/bin/openssl dgst -sha256 -sign "$KEY" -out "${ZIP%.zip}.sig" "$ZIP"
"$PY" - "$ZIP" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("boot", "packaging/windows/boot.py")
boot = importlib.util.module_from_spec(spec); spec.loader.exec_module(boot)
key = boot.public_key(open("packaging/update_key.pem").read())
assert boot.signed(sys.argv[1], key), "signature does not verify the way Windows will check it"
PY
printf '{"version": "%s"}\n' "$VERSION" > dist/updates/latest-win.json
echo "  [ok] Windows update $VERSION signed and verified with the Windows checker"
