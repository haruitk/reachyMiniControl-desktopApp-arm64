"""Attach the local Lite USB devices to SDK 1.15.1 catalog app sessions."""
import json
import subprocess
from pathlib import Path


def camera_device():
    for node in sorted(Path('/sys/class/video4linux').glob('video*')):
        if ('reachy' in (node / 'name').read_text().lower()
                and (node / 'index').read_text().strip() == '0'):
            return '/dev/' + node.name
    raise RuntimeError('Reachy USB camera is unavailable')


def audio_device(kind):
    result = subprocess.run(['pactl', '-f', 'json', 'list', kind], capture_output=True, text=True, timeout=4)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Ubuntu audio service unavailable.')
    for device in json.loads(result.stdout):
        name = device['name']
        if not name.endswith('.monitor') and 'reachy' in (name + str(device.get('properties', {}))).lower():
            return name
    raise RuntimeError('Reachy audio device unavailable in Ubuntu Sound settings.')


def init_usb_audio(media, log_level):
    from reachy_mini.media import audio_base, audio_gstreamer
    # The SDK uses this resolver both at startup and for later WAV playback.
    devices = {'Source': audio_device('sources'), 'Sink': audio_device('sinks')}
    audio_gstreamer.get_audio_device = devices.__getitem__
    audio_base.get_audio_device = devices.__getitem__
    media._init_audio(log_level)


def open_usb_camera(log_level):
    import os
    import select
    import threading
    import time
    import numpy as np
    from reachy_mini.media.camera_base import CameraBase
    from reachy_mini.media.camera_constants import ReachyMiniLiteCamSpecs

    class UsbCamera(CameraBase):
        def __init__(self):
            super().__init__(log_level)
            self.camera_specs = ReachyMiniLiteCamSpecs()
            self.set_resolution(self.camera_specs.default_resolution)
            self.lock = threading.Lock()
            self.process = None

        def _apply_resolution(self, resolution):
            self._resolution = resolution

        def open(self):
            with self.lock:
                if self.process is None:
                    helper = Path(__file__).resolve().with_name('usb_camera_capture.py')
                    self.process = subprocess.Popen(
                        ['/usr/bin/python3', '-I', str(helper), camera_device()],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def read(self):
            with self.lock:
                if self.process is None:
                    return None
                width, height = self.resolution
                process = self.process
                try:
                    process.stdin.write(f'{width} {height}\n'.encode())
                    process.stdin.flush()
                    fd = process.stdout.fileno()
                    deadline = time.monotonic() + 5
                    size = width * height * 3
                    frame = bytearray()
                    while len(frame) < size:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                            raise TimeoutError('Reachy USB camera timed out waiting for an image.')
                        chunk = os.read(fd, min(262144, size - len(frame)))
                        if not chunk:
                            raise BrokenPipeError
                        frame.extend(chunk)
                    return np.frombuffer(frame, dtype=np.uint8).reshape(height, width, 3)
                except (BrokenPipeError, TimeoutError) as exc:
                    self._stop()
                    raise RuntimeError(self.capture_error or str(exc) or 'Camera capture exited.') from exc

        def _stop(self):
            if self.process is None:
                return
            process, self.process = self.process, None
            process.terminate()
            try:
                _, error = process.communicate(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                _, error = process.communicate()
            self.capture_error = error.decode(errors='replace').strip()

        def close(self):
            with self.lock:
                self._stop()
                self._release_jpeg_encoder()

    camera = UsbCamera()
    camera.open()
    return camera


def install():
    from importlib.metadata import version
    if version('reachy-mini') != '1.15.1':
        return
    from reachy_mini import ReachyMini
    from reachy_mini.media.media_manager import MediaBackend
    native = ReachyMini._configure_mediamanager

    def configure(robot, media_backend, log_level):
        media = native(robot, media_backend, log_level)
        if (robot.connection_mode != 'localhost_only'
                or media_backend.lower() not in ('default', 'auto', 'local')
                or media.backend != MediaBackend.NO_MEDIA):
            return media
        try:
            media.camera = open_usb_camera(log_level)
        except Exception as exc:
            media.camera_error = str(exc)
            robot.logger.warning('Reachy USB camera unavailable: %s', exc)
        try:
            init_usb_audio(media, log_level)
        except Exception as exc:
            robot.logger.warning('Reachy USB audio unavailable: %s', exc)
        if media.camera is not None or media.audio is not None:
            media.backend = MediaBackend.LOCAL
        return media

    ReachyMini._configure_mediamanager = configure
