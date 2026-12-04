"""Launch the Lite daemon with local USB playback for bundled robot sounds."""
import json
import logging
import os
import subprocess
import threading
from pathlib import Path


class AssetSpeaker:
    def __init__(self, assets):
        self.assets = assets.resolve()
        self.process = None
        self.lock = threading.Lock()

    def stop(self):
        with self.lock:
            self._stop_locked()

    def _stop_locked(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
            try:
                self.process.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None

    def play(self, name):
        if Path(name).name != name or not name.endswith('.wav'):
            return False
        path = (self.assets / name).resolve()
        if path.parent != self.assets or not path.is_file():
            return False
        try:
            outputs = json.loads(subprocess.check_output(
                ['pactl', '-f', 'json', 'list', 'sinks'], text=True, timeout=1))
            sink = next(item['name'] for item in outputs if
                        'reachy' in (item['name'] + str(item.get('properties', {}))).lower())
            with self.lock:
                self._stop_locked()
                self.process = subprocess.Popen(['paplay','--device='+sink,str(path)])
        except (OSError, ValueError, StopIteration, subprocess.SubprocessError) as exc:
            # Playback is optional for a motor sequence.
            logging.getLogger(__name__).warning('Reachy speaker unavailable: %s',exc)
            return False
        return True


def main():
    import sys
    from telepresence_runtime import configure_launch
    configure_launch(sys.argv)
    import reachy_mini
    from reachy_mini.daemon.backend.abstract import Backend
    from reachy_mini.daemon.app.main import main as daemon_main
    speaker = AssetSpeaker(Path(reachy_mini.__file__).parent/'assets')
    native_play, native_stop = Backend.play_sound, Backend.stop_sound

    def play(backend, name):
        if backend._media_server is not None:
            return native_play(backend,name)
        return speaker.play(name)

    def stop(backend):
        if backend._media_server is not None:
            return native_stop(backend)
        speaker.stop()

    Backend.play_sound, Backend.stop_sound = play, stop
    os.environ['REACHY_DESKTOP_APP_MEDIA'] = '1'
    try:
        daemon_main()
    finally:
        Backend.play_sound, Backend.stop_sound = native_play, native_stop
        speaker.stop()


if __name__ == '__main__':
    main()
