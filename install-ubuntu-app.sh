#!/usr/bin/env bash
# Install the package and refresh the shortcuts created by the earlier SDK setup.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
read -r version < RELEASE_NOTES.txt
dpkg --validate-version "$version"
package="reachy-mini-controls_${version}_arm64.deb"
stage=$(mktemp -d /tmp/reachy-mini-install.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
install -m 644 "../$package" "$stage/$package"
chmod 711 "$stage"
sudo apt install "$stage/$package"
entry=/usr/share/applications/reachy-mini-controls.desktop
desktop=$(xdg-user-dir DESKTOP)
install -Dm755 "$entry" "$desktop/reachy-mini-controls.desktop"
install -Dm644 "$entry" "${XDG_DATA_HOME:-$HOME/.local/share}/applications/reachy-mini-controls.desktop"
gio set "$desktop/reachy-mini-controls.desktop" metadata::trusted true || true
