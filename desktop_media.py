"""Local USB camera and PulseAudio controls for the Reachy desktop window."""
import json
import os
import queue
import select
import subprocess
import threading
import time
import wave
from pathlib import Path
from desktop_messages import message_box
import tkinter as tk
from tkinter import filedialog, ttk

from desktop_paths import SDK_ROOT
from desktop_app_media import audio_device

import cv2
from PIL import Image, ImageTk


def camera_device():
    for node in sorted(Path('/sys/class/video4linux').glob('video*')):
        if 'reachy' in (node / 'name').read_text().lower() and (node / 'index').read_text().strip() == '0':
            return '/dev/' + node.name
    raise RuntimeError('Reachy camera unavailable. Check its USB connection.')


def record_clip(seconds=3):
    target = seconds * 16000 * 2 * 2
    data = bytearray()
    cmd = ['parec', '--device=' + audio_device('sources'), '--raw', '--format=s16le', '--rate=16000', '--channels=2']
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            deadline = time.monotonic() + 8
            while len(data) < target:
                timeout = max(0, deadline - time.monotonic())
                if not select.select([proc.stdout], [], [], timeout)[0]:
                    raise RuntimeError('No microphone samples arrived.')
                chunk = os.read(proc.stdout.fileno(), min(16384, target - len(data)))
                if not chunk:
                    raise RuntimeError(proc.stderr.read().decode().strip() or 'Microphone disconnected.')
                data.extend(chunk)
        finally:
            proc.terminate()
    return data


def play(path):
    cmd = ['paplay', '--device=' + audio_device('sinks'), str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Playback failed.')


def add_media(frame):
    panel = ttk.Frame(frame)
    panel.pack(fill='x')
    preview = ttk.Label(panel)
    preview.pack()
    status = tk.StringVar(value='USB media ready to open.')
    message_box(panel, status)
    frames = queue.Queue(maxsize=1)
    events = queue.Queue()
    stop = threading.Event()
    camera_active = False
    last_frame = 0.0
    media_requested = False
    viewer_callback = None
    checking = False

    def capture():
        cap = None
        try:
            cap = cv2.VideoCapture(camera_device(), cv2.CAP_V4L2)
            if not cap.isOpened():
                raise RuntimeError('Could not open Reachy camera. Close other camera viewers.')
            while not stop.is_set():
                ok, image = cap.read()
                if not ok:
                    raise RuntimeError('Could not read a camera frame.')
                if frames.empty():
                    h, w = image.shape[:2]
                    resized = cv2.resize(image, (360, max(1, round(360*h/w))))
                    frames.put_nowait(cv2.cvtColor(resized, cv2.COLOR_BGR2RGB))
        except Exception as exc:
            events.put(('camera_error', str(exc)))
        finally:
            if cap is not None:
                cap.release()
            events.put(('camera_closed', ''))

    def sync_capture():
        nonlocal camera_active, last_frame
        if media_requested or viewer_callback:
            if not camera_active and not checking:
                camera_active = True
                last_frame = 0.0
                stop.clear()
                threading.Thread(target=capture, daemon=True).start()
        elif camera_active:
            stop.set()
        camera_button.configure(text='Close camera' if media_requested else 'Open camera')

    def set_viewer_camera(callback):
        nonlocal viewer_callback
        viewer_callback = callback
        sync_capture()

    def close_preview():
        nonlocal media_requested
        media_requested = False
        preview.configure(image='')
        preview.image = None
        sync_capture()

    def camera():
        nonlocal media_requested
        if media_requested:
            close_preview()
            status.set('Camera closed.')
        else:
            media_requested = True
            status.set('Opening Reachy camera…')
            sync_capture()

    camera_button = ttk.Button(panel, text='Open camera', command=camera)
    camera_button.pack(fill='x', pady=2)
    audio_buttons = []
    def audio(action):
        nonlocal checking
        if action == 'Check camera and microphone':
            if camera_active and time.monotonic() - last_frame > 1.5:
                status.set('Close the stalled camera preview, then run the check again.')
                return
            checking = True
            live = camera_active
            camera_button.state(['disabled'])
        elif action == 'Play audio file':
            path = filedialog.askopenfilename(filetypes=[('WAV audio', '*.wav')])
            if not path:
                return
        elif action == 'Repair and test speaker':
            pass
        elif action == 'Test speaker':
            path = '/usr/share/sounds/alsa/Front_Center.wav'
        else:
            path = filedialog.asksaveasfilename(initialfile='reachy-microphone.wav', defaultextension='.wav', filetypes=[('WAV audio', '*.wav')])
            if not path:
                return
        for button in audio_buttons:
            button.state(['disabled'])
        status.set('Recording three seconds…' if action.startswith('Record') else 'Playing through Reachy…')
        def worker():
            try:
                if action == 'Check camera and microphone':
                    from media_check import check_devices
                    report = check_devices(live)
                    # Keep just the result for troubleshooting from the desktop.
                    log = SDK_ROOT / 'runtime' / 'last-media-check.json'
                    try:
                        log.parent.mkdir(exist_ok=True)
                        log.write_text(json.dumps({'time': time.strftime('%Y-%m-%d %H:%M:%S %Z'), **report}, indent=2))
                    except OSError:
                        pass
                    events.put(('device_check', '\n'.join(f'{key}: {value}' for key,value in report.items())))
                    return
                if action == 'Repair and test speaker':
                    from speaker_repair import repair
                    message = repair()
                elif action.startswith('Record'):
                    samples = record_clip()
                    with wave.open(path, 'wb') as wav:
                        wav.setparams((2, 2, 16000, 0, 'NONE', 'not compressed'))
                        wav.writeframes(samples)
                    message = 'Saved ' + Path(path).name
                else:
                    play(path)
                    message = 'Playback finished.'
            except Exception as exc:
                message = str(exc)
            events.put(('device_check' if action == 'Check camera and microphone' else 'audio_done', message))
        if action == 'Check camera and microphone':
            status.set('Checking the camera and reading one second of microphone audio…')
        threading.Thread(target=worker, daemon=True).start()

    for label in ('Check camera and microphone', 'Test speaker', 'Repair and test speaker', 'Record microphone (3 seconds)', 'Play audio file'):
        button = ttk.Button(panel, text=label, command=lambda name=label: audio(name))
        button.pack(fill='x', pady=2)
        audio_buttons.append(button)

    levels = ttk.Frame(panel)
    levels.pack(fill='x', pady=(8, 0))
    def adjust(kind, amount):
        def worker():
            try:
                name = audio_device(kind)
                role = 'sink' if kind == 'sinks' else 'source'
                response = subprocess.run(['pactl', '-f', 'json', 'list', kind], capture_output=True,
                                          text=True, timeout=4, check=True)
                device = next(d for d in json.loads(response.stdout) if d['name'] == name)
                volume = max(round(channel['value'] * 100 / 65536) for channel in device['volume'].values())
                value = max(0, min(100, volume + amount))
                subprocess.run(['pactl', 'set-' + role + '-volume', name, f'{value}%'],
                               capture_output=True, text=True, check=True, timeout=4)
                msg = ('Speaker' if kind == 'sinks' else 'Microphone') + f' volume {value}%'
            except Exception as exc:
                msg = str(exc)
            events.put(('level_done', msg))
        for button in level_buttons:
            button.state(['disabled'])
        threading.Thread(target=worker, daemon=True).start()
    from desktop_direction import add_direction
    add_direction(panel)
    level_buttons = []
    for row,(text,kind) in enumerate([('Speaker volume','sinks'),('Microphone gain','sources')]):
        ttk.Label(levels,text=text).grid(row=row,column=0,sticky='w')
        for col,step in enumerate((-5,5),start=1):
            button = ttk.Button(levels,text=f'{step:+}%',width=5,command=lambda k=kind,n=step: adjust(k,n))
            button.grid(row=row,column=col)
            level_buttons.append(button)

    def refresh():
        nonlocal camera_active, last_frame, media_requested, viewer_callback, checking
        if not frames.empty():
            frame_image = Image.fromarray(frames.get_nowait())
            last_frame = time.monotonic()
            if media_requested:
                preview.image = ImageTk.PhotoImage(frame_image)
                preview.configure(image=preview.image)
                if status.get() == 'Opening Reachy camera…':
                    status.set('Camera live.')
            if viewer_callback:
                viewer_callback(frame_image, None)
        while not events.empty():
            kind, detail = events.get_nowait()
            if kind == 'camera_error':
                if viewer_callback:
                    viewer_callback(None, detail)
                viewer_callback = None
                close_preview()
                status.set(detail)
            elif kind == 'camera_closed':
                camera_active = False
                sync_capture()
            else:
                status.set(detail)
                if kind == 'level_done':
                    for button in level_buttons:
                        button.state(['!disabled'])
                if kind == 'device_check':
                    checking = False
                    sync_capture()
                    camera_button.state(['!disabled'])
                if kind in ('audio_done', 'device_check'):
                    for button in audio_buttons:
                        button.state(['!disabled'])
        panel.after(60, refresh)
    frame.bind('<Unmap>', lambda event: close_preview() if event.widget == frame else None, add='+')
    panel.bind('<Destroy>', lambda event: stop.set() if event.widget == panel else None)
    refresh()
    return set_viewer_camera
