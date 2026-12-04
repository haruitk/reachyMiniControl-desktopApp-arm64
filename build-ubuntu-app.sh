#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
read -r version < RELEASE_NOTES.txt
dpkg --validate-version "$version"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
app="$stage/usr/share/reachy-mini-controls"
install -d "$app/assets" "$stage/DEBIAN" "$stage/usr/share/doc/reachy-mini-controls"
install -m644 RELEASE_NOTES.txt controls.py desktop_{account,app_media,catalog,direction,joystick,library,media,messages,paths,settings,shell,viewer}.py media_check.py speaker_repair.py "$app/"
install -m644 assets/reachy-mini-controls.png "$app/assets/"
install -Dm644 assets/reachy-mini-controls.png "$stage/usr/share/icons/hicolor/256x256/apps/reachy-mini-controls.png"
install -Dm755 launchers/reachy-mini-controls "$stage/usr/bin/reachy-mini-controls"
entry="$stage/usr/share/applications/reachy-mini-controls.desktop"
install -Dm644 launchers/reachy-mini-controls.desktop "$entry"
sed -i 's|^Exec=.*|Exec=/usr/bin/reachy-mini-controls|; s|^Icon=.*|Icon=reachy-mini-controls|' "$entry"
desktop-file-validate "$entry"
cat > "$stage/DEBIAN/control" <<META
Package: reachy-mini-controls
Version: $version
Architecture: arm64
Maintainer: Reachy Mini Controls local build <local@localhost>
Depends: python3, python3-tk, python3-pil.imagetk, python3-packaging, python3-opencv, python3-scipy, python3-numpy, pulseaudio-utils, alsa-utils, zenity
Description: Reachy Mini Lite desktop controls for Ubuntu on ARM64
 Graphical controls for the prepared local USB robot SDK environment.
META
cat > "$stage/usr/share/doc/reachy-mini-controls/copyright" <<'CREDIT'
The Reachy Mini application icon is from Pollen Robotics' reachy-mini-desktop-app
(src-tauri/icons/128x128@2x.png), distributed under Apache-2.0.
https://github.com/pollen-robotics/reachy-mini-desktop-app
The Apache License is available at /usr/share/common-licenses/Apache-2.0.
CREDIT
dpkg-deb --root-owner-group --build "$stage" "../reachy-mini-controls_${version}_arm64.deb"
