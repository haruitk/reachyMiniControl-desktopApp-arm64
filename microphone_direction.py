"""Read direction metadata from Reachy's USB microphone using the SDK interpreter."""
import json
import math
import select
import sys


def stream(sensor, output, stopping):
    if not sensor.available:
        raise RuntimeError('Reachy microphone array unavailable. Check the USB connection and permissions.')
    while not stopping(0.16):
        reading = sensor.get_DoA()
        if reading is None or not math.isfinite(reading[0]):
            record = {'angle': None, 'speech': False}
        else:
            angle, speech = reading
            record = {'angle': angle, 'speech': speech}
        print(json.dumps(record), file=output, flush=True)


def main():
    from reachy_mini.media.audio_doa import AudioDoA
    sensor = AudioDoA()
    try:
        # Parent closes the pipe when the panel closes, including on app exit.
        stream(sensor, sys.stdout, lambda t: bool(select.select([sys.stdin], [], [], t)[0]))
    finally:
        sensor.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'error': str(exc)}), flush=True)
        sys.exit(1)
