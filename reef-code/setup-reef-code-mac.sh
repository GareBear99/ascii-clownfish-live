#!/bin/sh
# The Reef Code — Desktop launch app for macOS.
# Run from anywhere:  sh reef-code/setup-reef-code-mac.sh
# Needs Node.js + the Electron shell installed once:
#   cd reef-code/electron && npm install
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Desktop/The Reef Code.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/MacOS/The Reef Code" <<EOS
#!/bin/sh
cd "$HERE/electron"
exec ./node_modules/.bin/electron .
EOS
chmod +x "$APP/Contents/MacOS/The Reef Code"
cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>The Reef Code</string>
  <key>CFBundleDisplayName</key><string>The Reef Code</string>
  <key>CFBundleIdentifier</key><string>com.garebearproductionz.thereefcode</string>
  <key>CFBundleExecutable</key><string>The Reef Code</string>
  <key>CFBundleIconFile</key><string>TheReefCode</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.5.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
EOF
cp "$HERE/assets/icon.png" "$APP/Contents/Resources/icon.png"
ICONSET="$(mktemp -d)/TheReefCode.iconset"
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$HERE/assets/icon.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$HERE/assets/icon.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/TheReefCode.icns"
xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true
touch "$APP"
echo "The Reef Code.app is on your Desktop: $APP"
