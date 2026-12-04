#!/bin/bash
set -eu
cd "$(dirname "$(readlink -f "$0")")"
entry=launchers/reachy-mini-controls.desktop
desktop=$(xdg-user-dir DESKTOP)
install -Dm755 "$entry" "$desktop/reachy-mini-controls.desktop"
install -Dm755 "$entry" "$HOME/.local/share/applications/reachy-mini-controls.desktop"
gio set "$desktop/reachy-mini-controls.desktop" metadata::trusted true || true
exec /usr/bin/python3 "$PWD/controls.py"
