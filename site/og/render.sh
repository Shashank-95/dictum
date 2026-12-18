#!/bin/bash
# Renders og.html to a PNG, then public/og.jpg (2400x1260, JPEG, under 300 KB for WhatsApp).
cd "$(dirname "$0")"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars \
  --force-device-scale-factor=2 --window-size=1200,630 --virtual-time-budget=6000 \
  --screenshot="$PWD/og.png" "file://$PWD/og.html" 2>/dev/null
sips -s format jpeg -s formatOptions 86 og.png --out ../public/og.jpg >/dev/null && rm og.png
# App icon (180px PNG for Slack, iMessage, iOS): renders icon.html to public/apple-touch-icon.png
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --hide-scrollbars --window-size=180,180 --screenshot="$PWD/../public/apple-touch-icon.png" "file://$PWD/icon.html" 2>/dev/null
