#!/usr/bin/env bash
# Source this file to use the isolated Reachy Mini SDK.
export REACHY_MINI_HOME="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$REACHY_MINI_HOME/env/bin:$REACHY_MINI_HOME/tools:$PATH"
export PYTHONNOUSERSITE=1
export GST_PLUGIN_SYSTEM_PATH_1_0="$REACHY_MINI_HOME/env/lib/gstreamer-1.0"
export GI_TYPELIB_PATH="$REACHY_MINI_HOME/env/lib/girepository-1.0"
export XDG_CACHE_HOME="$REACHY_MINI_HOME/runtime/cache"
export XDG_CONFIG_HOME="$REACHY_MINI_HOME/runtime/config"
export XDG_DATA_HOME="$REACHY_MINI_HOME/runtime/data"
export UV_CACHE_DIR="$REACHY_MINI_HOME/runtime/cache/uv"
mkdir -p "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
if [[ -d "$REACHY_MINI_HOME/runtime/webrtc-plugins" ]]; then
    export GST_PLUGIN_PATH_1_0="$REACHY_MINI_HOME/runtime/webrtc-plugins${GST_PLUGIN_PATH_1_0:+:$GST_PLUGIN_PATH_1_0}"
fi
