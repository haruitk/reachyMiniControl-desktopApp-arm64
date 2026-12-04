#!/usr/bin/env bash
# Build WebRTC against the same GStreamer libraries as the Reachy SDK.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
source ./activate.sh
if python telepresence_runtime.py; then
    echo "The SDK already has its WebRTC plugins."
    exit 0
fi
exec 9>runtime/webrtc-install.lock
flock -n 9 || { echo "WebRTC installation is already running."; exit 1; }
exec > >(tee runtime/webrtc-install.log) 2>&1
trap 'echo "Installation stopped on line $LINENO. See runtime/webrtc-install.log."' ERR
sdk="$REACHY_MINI_HOME/env"
export PKG_CONFIG_PATH="$sdk/lib/pkgconfig:$sdk/share/pkgconfig"
version=$(pkg-config --modversion gstreamer-1.0)
build=$(mktemp -d "$REACHY_MINI_HOME/runtime/webrtc-build.XXXXXX")
prefix=$(mktemp -d "$REACHY_MINI_HOME/runtime/webrtc-libs.XXXXXX")
cleanup() {
    rm -rf -- "$build"
    if [[ $(readlink "$REACHY_MINI_HOME/runtime/webrtc-plugins" || true) != "$plugins" ]]; then
        rm -rf -- "$prefix"
    fi
}
plugins="$prefix/lib/gstreamer-1.0"
trap cleanup EXIT
cd "$build"
fetch_source() {
    local name=$1 url=$2
    mkdir "$name"
    curl --fail --location --retry 2 --silent --show-error "$url" -o "$name.tar"
    tar -xf "$name.tar" -C "$name" --strip-components=1
}
echo "Downloading GStreamer $version sources and WebRTC dependencies..."
fetch_source bad "https://gstreamer.freedesktop.org/src/gst-plugins-bad/gst-plugins-bad-$version.tar.xz"
fetch_source nice https://github.com/libnice/libnice/archive/refs/tags/0.1.23.tar.gz
fetch_source srtp https://github.com/cisco/libsrtp/archive/refs/tags/v2.6.0.tar.gz
fetch_source rs https://github.com/GStreamer/gst-plugins-rs/archive/refs/tags/0.14.5.tar.gz
uv venv --python "$sdk/bin/python" "$build/tools"
uv pip install --python "$build/tools/bin/python" 'meson>=1.4,<2' ninja patchelf packaging
export PATH="$build/tools/bin:$PATH"
export CARGO_HOME="$build/cargo" RUSTUP_HOME="$build/rustup"
curl --fail --silent --show-error https://sh.rustup.rs -o rustup-init.sh
sh rustup-init.sh -y --profile minimal --no-modify-path --default-toolchain stable
export PATH="$CARGO_HOME/bin:$PATH"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig:$PKG_CONFIG_PATH"
export CPPFLAGS="-I$sdk/include"
export LDFLAGS="-L$prefix/lib -L$sdk/lib -Wl,-rpath,$prefix/lib:$sdk/lib"
(
    cd srtp
    ./configure --prefix="$prefix" --enable-openssl --with-openssl-dir="$sdk" --enable-shared
    make -j2 shared_library
    make install
)
meson setup nice-build nice --prefix="$prefix" --libdir=lib -Dauto_features=disabled \
    -Dgstreamer=enabled -Dcrypto-library=openssl
ninja -C nice-build -j2
meson install -C nice-build --no-rebuild
meson setup bad-build bad --prefix="$prefix" --libdir=lib -Dauto_features=disabled \
    -Dwebrtc=enabled -Ddtls=enabled -Dsrtp=enabled -Dsctp=enabled
ninja -C bad-build -j2 ext/webrtc/libgstwebrtc.so ext/srtp/libgstsrtp.so
install -m755 bad-build/ext/{webrtc/libgstwebrtc,srtp/libgstsrtp}.so "$plugins/"
install -m755 bad-build/gst-libs/gst/webrtc/nice/libgstwebrtcnice-1.0.so.0 "$prefix/lib/"
cargo build --manifest-path rs/Cargo.toml --locked --release -j2 -p gst-plugin-webrtc
install -m755 rs/target/release/libgstrswebrtc.so "$plugins/"
while IFS= read -r -d '' lib; do
    patchelf --set-rpath "$prefix/lib:$sdk/lib" "$lib"
done < <(find "$prefix/lib" -type f -name '*.so*' -print0)
(
    export GST_PLUGIN_PATH_1_0="$plugins" GST_REGISTRY_1_0="$build/test-registry.bin"
    "$sdk/bin/python" "$REACHY_MINI_HOME/telepresence_runtime.py"
    "$sdk/bin/python" - <<'PY'
import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst
Gst.init(None)
sink = Gst.ElementFactory.make("webrtcsink")
sink.set_property("run-signalling-server", True)
peer = Gst.ElementFactory.make("webrtcbin")
try:
    if peer.set_state(Gst.State.READY) == Gst.StateChangeReturn.FAILURE:
        raise SystemExit("webrtcbin could not initialize its transport")
finally:
    peer.set_state(Gst.State.NULL)
PY
)
ln -s "$plugins" "$build/verified"
mv -Tf "$build/verified" "$REACHY_MINI_HOME/runtime/webrtc-plugins"
echo "WebRTC plugins are ready. Select Use WebRTC on next daemon launch in Controls."
