#!/usr/bin/env bash
set -e
exec /bin/bash --rcfile "$(dirname -- "$(readlink -f -- "$0")")/shell-rc.sh" -i
