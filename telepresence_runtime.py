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


def usb2_lite_camera(device):
    node = Path('/sys/class/video4linux') / Path(device).name
    try:
        for parent in node.resolve(strict=True).parents:
            if (parent / 'idVendor').is_file():
                return ((parent / 'idVendor').read_text().strip() == '38fb'
                        and (parent / 'idProduct').read_text().strip() == '1002'
                        and float((parent / 'speed').read_text()) <= 480)
    except (OSError, ValueError):
        pass
    return False


def configure_shared_buffers():
    """Supply FD-backed frames when the SDK's compiled shm allocator is a stub."""
    import os
    import tempfile
    import gi
    gi.require_version('GstAllocators', '1.0')
    from gi.repository import Gst, GstAllocators

    Gst.init(None)
    GstAllocators.ShmAllocator.init_once()
    current = GstAllocators.ShmAllocator.get()
    if current is not None and Gst.Allocator.alloc(current, 4096, None) is not None:
        return

    class DesktopShmAllocator(GstAllocators.ShmAllocator):
        def do_alloc(self, size, params):
            offset = (params.prefix + params.align) & ~params.align
            capacity = max(1, offset + size + params.padding)
            # The temporary file is unlinked. GstFdMemory owns its duplicated FD.
            with tempfile.TemporaryFile(dir='/dev/shm') as backing:
                backing.truncate(capacity)
                fd = os.dup(backing.fileno())
            memory = GstAllocators.FdAllocator.alloc(
                GstAllocators.FdAllocator.new(), fd, capacity, GstAllocators.FdMemoryFlags.NONE)
            if memory is None:
                os.close(fd)
                return None
            memory.resize(offset, size)
            return memory

    Gst.Allocator.register('shm', DesktopShmAllocator())


def configure_usb_camera():
    from reachy_mini.media import media_server
    from gi.repository import GLib, Gst
    from desktop_app_media import open_usb_camera

    configure_shared_buffers()

    class DesktopMediaServer(media_server.GstMediaServer):
        _raw_usb_camera = False
        _capture = None

        def _build_pipeline(self):
            super()._build_pipeline()
            # The SDK resets the pipeline on failure, flushing the async bus.
            # Record errors as they are posted, before that reset.
            def capture_error(bus, message, _data):
                if message.type == Gst.MessageType.ERROR:
                    error, debug = message.parse_error()
                    self._logger.error("WebRTC startup/stream error from %s: %s (%s)",
                                       message.src.get_name(), error.message, debug)
                return Gst.BusSyncReply.PASS

            self._bus_sender.set_sync_handler(capture_error, None)

        @property
        def framerate(self):
            if self._raw_usb_camera:
                return media_server.IPC_FPS
            return super().framerate

        def _build_v4l2_source(self, device_path):
            if self.resolution != (1920, 1080) or not usb2_lite_camera(device_path):
                return super()._build_v4l2_source(device_path)
            self._raw_usb_camera = True
            self._logger.info("Telepresence camera %s: using Ubuntu OpenCV capture", device_path)
            source = Gst.ElementFactory.make('appsrc')
            source.set_property('is-live', True)
            source.set_property('do-timestamp', True)
            source.set_property('format', Gst.Format.TIME)
            source.set_property('caps', Gst.Caps.from_string(
                f'video/x-raw,format=BGR,width=1920,height=1080,framerate={self.framerate}/1'))
            source.connect('need-data', self._supply_frame)
            return [source, Gst.ElementFactory.make('videoconvert'),
                    Gst.ElementFactory.make('videorate')]

        def _supply_frame(self, source, _length):
            try:
                if self._capture is None:
                    self._capture = open_usb_camera(self._log_level)
                frame = self._capture.read()
                if frame is None or frame.shape != (1080, 1920, 3):
                    raise RuntimeError('Reachy camera returned an incomplete frame')
                buffer = Gst.Buffer.new_wrapped(frame.tobytes())
                buffer.duration = Gst.SECOND // self.framerate
                source.emit('push-buffer', buffer)
            except Exception as exc:
                self._logger.error("Telepresence camera capture failed: %s", exc)
                error = GLib.Error.new_literal(Gst.ResourceError.quark(), str(exc),
                                               Gst.ResourceError.READ)
                source.post_message(Gst.Message.new_error(source, error, 'OpenCV camera capture'))
                source.emit('end-of-stream')

        def _close_capture(self):
            if self._capture is not None:
                self._capture.close()
                self._capture = None

        def start(self):
            running = super().start()
            if not running:
                self._close_capture()
            return running

        def stop(self):
            try:
                super().stop()
            finally:
                self._close_capture()

    media_server.GstMediaServer = DesktopMediaServer


def configure_launch(argv):
    if MODE_FILE.exists() and '--no-media' in argv:
        missing = missing_elements()
        if missing:
            print('WebRTC unavailable, using local USB media. Missing ' + ', '.join(missing), file=sys.stderr)
        else:
            configure_usb_camera()
            argv.remove('--no-media')


if __name__ == '__main__':
    missing = missing_elements()
    if missing:
        sys.exit('Missing SDK streaming plugins: ' + ', '.join(missing))
