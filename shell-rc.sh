source "$(dirname -- "${BASH_SOURCE[0]}")/activate.sh"
cd "$REACHY_MINI_HOME"
PS1='(reachy-mini) \u@\h:\w\$ '
printf '\nReachy Mini SDK 1.15.1 — Python 3.12\n'
printf 'For Lite USB, start the Reachy Mini Lite - Motors desktop shortcut.\n'
printf 'Check the connection: python examples/check_connection.py\n'
printf 'Camera/audio streaming is not configured; the Motors shortcut uses --no-media.\n\n'
