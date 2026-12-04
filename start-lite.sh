#!/usr/bin/env bash
set -e
source "$(dirname -- "$(readlink -f -- "$0")")/activate.sh"
printf 'Starting Reachy Mini Lite motor service. Local desktop apps access USB media directly.\n'
printf 'API controls: http://127.0.0.1:8000/docs\nKeep this terminal open. Press Ctrl+C to stop.\n\n'
set +e
python "$REACHY_MINI_HOME/desktop_daemon.py" --desktop-app-daemon --no-media --no-wake-up-on-start --fastapi-host 127.0.0.1 "$@"
result=$?
if (( result != 0 )); then
    printf '\nThe service stopped with error %s.\n' "$result"
    printf 'Check the USB data cable, robot power, and run Reachy Mini USB Setup once.\n'
    read -r -p 'Press Enter to close.'
fi
exit "$result"
