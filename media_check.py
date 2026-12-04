"""Probe the desktop's selected Reachy devices. Output measurements only."""
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

from desktop_media import audio_device, camera_device, record_clip


def read_camera():
    device = camera_device()
    if not Path(device).exists():
        raise RuntimeError(f'{device} is unavailable in this session.')
    capture = cv2.VideoCapture(device, cv2.CAP_V4L2)
    try:
        if not capture.isOpened():
            raise RuntimeError(f'Could not open {device}. Close other camera viewers.')
        ok, image = capture.read()
        if not ok or image is None or not image.size:
            raise RuntimeError('Opened the camera but received no frame.')
        h, w = image.shape[:2]
        return f'Received a {w} × {h} frame.'
    finally:
        capture.release()


def check_devices(preview_live=False):
    results = {}
    if preview_live:
        results['Camera'] = 'Verified by live preview.'
    else:
        # Some V4L drivers can block inside read() if a camera drops off the bus.
        try:
            run = subprocess.run(['/usr/bin/python3', str(Path(__file__).resolve()), '--camera'],
                                 capture_output=True, text=True, timeout=6, check=True)
            results['Camera'] = json.loads(run.stdout)
        except subprocess.TimeoutExpired:
            results['Camera'] = 'No frame within six seconds.'
        except (ValueError, subprocess.CalledProcessError) as exc:
            results['Camera'] = f'Camera probe failed: {exc}'
    try:
        samples = np.frombuffer(record_clip(seconds=1), dtype='<i2').astype('float64')
        rms = np.sqrt(np.mean(samples*samples))
        level = f'{20*np.log10(rms/32768):.1f} dBFS' if rms else 'digital silence'
        results['Microphone'] = f'Received one second of stereo audio ({level}).'
    except Exception as exc:
        results['Microphone'] = str(exc).splitlines()[-1]
    try:
        audio_device('sinks')
        results['Speaker'] = 'Output detected. Use Test speaker to confirm playback.'
    except Exception as exc:
        results['Speaker'] = str(exc).splitlines()[-1]
    return results


if __name__ == '__main__':
    try:
        print(json.dumps(read_camera()))
    except Exception as exc:
        print(json.dumps(str(exc)))
