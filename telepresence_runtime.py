"""Inspect WebRTC elements in the same GStreamer runtime as the robot daemon."""
import sys
from pathlib import Path

MODE_FILE = Path(__file__).resolve().parent / 'runtime' / 'use-webrtc'


def missing_elements():
    import gi
    gi.require_version('Gst', '1.0')
    from gi.repository import Gst
    Gst.init(None)
    required = ('webrtcsink', 'webrtcbin', 'nicesrc', 'nicesink', 'srtpenc', 'srtpdec',
                'dtlssrtpenc', 'dtlssrtpdec', 'opusenc', 'opusdec')
    return [name for name in required if Gst.ElementFactory.find(name) is None]


def configure_launch(argv):
    if MODE_FILE.exists() and '--no-media' in argv:
        missing = missing_elements()
        if missing:
            print('WebRTC unavailable, using local USB media. Missing ' + ', '.join(missing), file=sys.stderr)
        else:
            argv.remove('--no-media')


if __name__ == '__main__':
    missing = missing_elements()
    if missing:
        sys.exit('Missing SDK streaming plugins: ' + ', '.join(missing))
