#!/bin/bash
# Builds everything that gets published:
#
#   dist/Dictum.app                    self-contained app (Python and libraries inside)
#   dist/Dictum.dmg                    installer image for the website
#   dist/updates/dictum-X.Y.Z.zip      app code only, for copies already installed
#   dist/updates/dictum-X.Y.Z.sig      signature made with your private update key
#   dist/updates/latest.json           what the installed apps poll
#
#   bash packaging/build.sh            build all of it
#   bash packaging/build.sh update     only the code update (app bundle untouched)
#
# The private update key lives in ~/.dictum-release/ and must never be shared
# or put on the website. Whoever holds it can ship code to every installed copy.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
PY="$ROOT/.venv/bin/python"
SP="$ROOT/.venv/lib/python3.9/site-packages"
FW_SRC="/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework"
DIST="$ROOT/dist"
APP="$DIST/Dictum.app"
KEYDIR="$HOME/.dictum-release"
VERSION="$($PY -c 'from version import VERSION; print(VERSION)')"
CODE="app.py audio.py autostart.py cleanup.py config.py controller.py dictionary.py hinglish.py home_logic.py home_page.py home_window.py hotkey.py indicator.py inject.py keychain.py keys.py library.py onboarding.py pill_model.py setup_logic.py setup_page.py transcribe.py updater.py version.py"
MODE="${1:-all}"

echo "Dictum $VERSION"
mkdir -p "$DIST/updates" "$KEYDIR"
chmod 700 "$KEYDIR"

# -- update signing key (made once) ------------------------------------------
if [ ! -f "$KEYDIR/update_private.pem" ]; then
  /usr/bin/openssl genrsa -out "$KEYDIR/update_private.pem" 3072 2>/dev/null
  chmod 600 "$KEYDIR/update_private.pem"
  echo "  made a new update signing key in $KEYDIR"
fi
/usr/bin/openssl rsa -in "$KEYDIR/update_private.pem" -pubout -out "$ROOT/packaging/update_key.pem" 2>/dev/null

# -- code update package ------------------------------------------------------
ZIP="$DIST/updates/dictum-$VERSION.zip"
rm -f "$ZIP"
zip -q -X "$ZIP" $CODE
/usr/bin/openssl dgst -sha256 -sign "$KEYDIR/update_private.pem" -out "${ZIP%.zip}.sig" "$ZIP"
/usr/bin/openssl dgst -sha256 -verify "$ROOT/packaging/update_key.pem" -signature "${ZIP%.zip}.sig" "$ZIP" >/dev/null
printf '{"version": "%s"}\n' "$VERSION" > "$DIST/updates/latest.json"
echo "  [ok] update package signed and verified"
[ "$MODE" = "update" ] && exit 0

# -- app bundle ---------------------------------------------------------------
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Frameworks" "$APP/Contents/Resources/app"

# Python runtime, Apple Silicon slice only, without what a shipped app never uses
ditto --arch arm64 "$FW_SRC" "$APP/Contents/Frameworks/Python3.framework"
PYV="$APP/Contents/Frameworks/Python3.framework/Versions/3.9"
LIB="$PYV/lib/python3.9"
rm -rf "$PYV/bin" "$PYV/include" "$PYV/share" "$PYV/Headers" "$PYV/Resources/Python.app" \
       "$APP/Contents/Frameworks/Python3.framework/Headers" \
       "$LIB/test" "$LIB/idlelib" "$LIB/tkinter" "$LIB/turtledemo" "$LIB/ensurepip" \
       "$LIB/lib2to3" "$LIB/pydoc_data" "$LIB/config-3.9-darwin" "$LIB/site-packages"
mkdir -p "$LIB/site-packages"
find "$PYV" -name "__pycache__" -type d -prune -exec rm -rf {} +
echo "  [ok] Python runtime"

# Libraries: an explicit list, so nothing else from the dev environment leaks in
for item in numpy sounddevice.py _sounddevice.py _sounddevice_data cffi pycparser \
            objc PyObjCTools AppKit Foundation CoreFoundation Cocoa Quartz HIServices \
            ApplicationServices CoreText WebKit JavaScriptCore rumps requests urllib3 \
            certifi idna charset_normalizer; do
  [ -e "$SP/$item" ] && ditto "$SP/$item" "$LIB/site-packages/$item"
done
cp "$SP"/_cffi_backend*.so "$SP"/*__mypyc*.so "$LIB/site-packages/" 2>/dev/null || true
find "$LIB/site-packages" \( -name "__pycache__" -o -name "tests" -o -name "f2py" \) -type d -prune -exec rm -rf {} +
echo "  [ok] libraries"

# App code, boot loader, update key, icon
cp $CODE "$APP/Contents/Resources/app/"
cp packaging/boot.py packaging/update_key.pem "$APP/Contents/Resources/"
"$PY" packaging/make_icon.py "$DIST/icon" >/dev/null
cp "$DIST/icon/Dictum.icns" "$DIST/icon/menubar.png" "$APP/Contents/Resources/"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>Dictum</string>
    <key>CFBundleDisplayName</key><string>Dictum</string>
    <key>CFBundleIdentifier</key><string>app.dictum.Dictum</string>
    <key>CFBundleExecutable</key><string>Dictum</string>
    <key>CFBundleIconFile</key><string>Dictum</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>1.0</string>
    <key>CFBundleVersion</key><string>1</string>
    <key>LSMinimumSystemVersion</key><string>14.0</string>
    <key>LSArchitecturePriority</key><array><string>arm64</string></array>
    <key>LSUIElement</key><true/>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSPrincipalClass</key><string>NSApplication</string>
    <key>NSMicrophoneUsageDescription</key>
    <string>Dictum listens while you hold the dictation key, to turn your speech into text.</string>
</dict>
</plist>
PLIST

# Launcher
cc -arch arm64 -mmacosx-version-min=14.0 -O2 -Wno-deprecated-declarations \
   -o "$APP/Contents/MacOS/Dictum" packaging/launcher.c \
   -I"$FW_SRC/Versions/3.9/Headers" -F"$APP/Contents/Frameworks" -framework Python3 \
   -Wl,-rpath,@executable_path/../Frameworks
echo "  [ok] launcher"

# Sign inside-out (ad-hoc): every binary, then the framework, then the app
find "$APP" -type f \( -name "*.so" -o -name "*.dylib" \) -exec codesign --force --sign - {} \; 2>/dev/null
codesign --force --sign - "$PYV" 2>/dev/null
codesign --force --sign - "$APP"
codesign --verify --deep --strict "$APP"
echo "  [ok] signed and verified"

# Prove it runs on its own: no dev Python, no stray modules
OUT="$(env -i HOME="$HOME" PATH=/usr/bin:/bin DICTUM_SELFTEST=1 "$APP/Contents/MacOS/Dictum")"
echo "  $OUT"
echo "$OUT" | grep -q "outside the bundle: none"

# Installer image
STAGE="$(mktemp -d)"
ditto "$APP" "$STAGE/Dictum.app"
ln -s /Applications "$STAGE/Applications"
rm -f "$DIST/Dictum.dmg"
hdiutil create -quiet -volname "Dictum" -srcfolder "$STAGE" -ov -format UDZO "$DIST/Dictum.dmg"
rm -rf "$STAGE"
echo "  [ok] $(du -h "$DIST/Dictum.dmg" | cut -f1) installer, $(du -sh "$APP" | cut -f1) app"
