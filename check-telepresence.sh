#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
source ./activate.sh
export GST_DEBUG_NO_COLOR=1
export GST_DEBUG=2
exec > >(tee runtime/telepresence-check.log) 2>&1
python - <<'PY'
import json
import logging
import socket
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

def api(path, method='GET'):
    with urlopen(Request('http://127.0.0.1:8000/api/' + path, method=method), timeout=20) as r:
        return json.load(r)

def discovery():
    status = api('hf-auth/central-robot-status')
    print('Discovery:', len(status.get('robots') or []), 'visible;', status.get('reason') or 'request completed')

status = api('media/status')
print('Daemon media:', status, flush=True)
if status.get('no_media'):
    raise SystemExit('Daemon started with --no-media. Check the WebRTC launch setting.')
try:
    if not status['available'] or status['released']:
        print('Retrying media acquisition in the running daemon...', flush=True)
        api('media/acquire', 'POST')
    if api('media/status')['available']:
        discovery()
        raise SystemExit(0)
except URLError as exc:
    print('Daemon retry:', exc, flush=True)

from telepresence_runtime import configure_usb_camera
from reachy_mini.media import media_server as m
from gi.repository import Gst
logging.basicConfig(level=logging.INFO)
configure_usb_camera()
with socket.socket() as s:
    if s.connect_ex(('127.0.0.1',8443)) == 0:
        print('A listener is already using the default local signaling port 8443.', flush=True)
with tempfile.TemporaryDirectory(prefix='reachy-media-') as temp:
    # Test in a private socket directory, without replacing the daemon's socket.
    m.CAMERA_SOCKET_PATH = str(Path(temp) / 'camera.sock')
    m.is_local_camera_available = lambda: False
    server = m.GstMediaServer(enable_turn=False)
    try:
        sink = next(e for e in server._pipeline_sender.iterate_elements()
                    if e.get_factory().get_name() == 'webrtcsink')
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port = s.getsockname()[1]
        sink.set_property('signalling-server-host','127.0.0.1')
        sink.set_property('signalling-server-port',port)
        sink.get_property('signaller').set_property('uri',f'ws://127.0.0.1:{port}')
        if not server.start():
            raise SystemExit('Local media test failed. See the element error above.')
        time.sleep(3)
        state=server._pipeline_sender.get_state(Gst.SECOND)
        if state.state != Gst.State.PLAYING or not server.is_running:
            raise SystemExit('Local media pipeline stopped during the test.')
        print('Isolated media pipeline reached PLAYING. Compare daemon and test errors in the log.')
    finally:
        server.stop()
        server.close()
PY
