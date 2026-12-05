#!/bin/sh
# Build The Reef Code native shell on macOS (Intel x64 / arm64).
set -e
cd "$(dirname "$0")"
ARCH="${1:-$(uname -m)}"
cc -O3 -ffp-contract=off -Wall -Wextra -Wno-unused-parameter -arch "$ARCH" \
  -o TheReefCode src/reef_clownfish.c src/reef_life.c src/reef_school.c \
  src/reef_sim.c src/reef_view.c src/shell.c src/main_mac.m \
  -framework Cocoa -framework OpenGL -lm
# .app bundle with icon
APP="The Reef Code.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp TheReefCode "$APP/Contents/MacOS/TheReefCode"
cp ../assets/icon.png "$APP/Contents/Resources/icon.png" 2>/dev/null || true
cat > "$APP/Contents/Info.plist" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>The Reef Code</string>
<key>CFBundleDisplayName</key><string>The Reef Code</string>
<key>CFBundleIdentifier</key><string>com.garebearproductionz.thereefcode</string>
<key>CFBundleExecutable</key><string>TheReefCode</string>
<key>CFBundleIconFile</key><string>icon.png</string>
<key>CFBundleShortVersionString</key><string>1.6.0-native</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
echo "built $APP ($ARCH)"
ls -lh TheReefCode
