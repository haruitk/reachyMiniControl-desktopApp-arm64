#!/usr/bin/python3
import json
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from desktop_messages import message_box
from desktop_paths import APP_DIR, SDK_ROOT as ROOT
API = 'http://127.0.0.1:8000/api/'

def api(path, method='GET', timeout=2):
    with urlopen(Request(API + path, method=method), timeout=timeout) as response:
        return json.load(response)

def sdk(*args, **options):
    return subprocess.Popen(['/bin/bash', '-c', 'source ./activate.sh && exec "$@"', 'sdk', *args], cwd=ROOT, **options)

def usb_devices():
    found = set()
    ids = {('1a86', '55d3'): 'Motor USB', ('38fb', '1002'): 'Camera', ('38fb', '1001'): 'Audio'}
    for vendor in Path('/sys/bus/usb/devices').glob('*/idVendor'):
        try:
            pair = (vendor.read_text().strip(), vendor.with_name('idProduct').read_text().strip())
        except OSError:
            continue
        if pair in ids:
            found.add(ids[pair])
    return [name for name in ids.values() if name in found]


def service_job(route):
    job = api(route, 'POST')['job_id']
    for _ in range(180):
        result = api('apps/job-status/' + job)
        if result['status'] == 'done':
            return
        if result['status'] == 'failed':
            raise RuntimeError(' '.join(result['logs'][-2:]) or 'Service operation failed.')
        time.sleep(.5)
    raise RuntimeError('Service operation is still pending. Check service status.')


def start_service():
    proc = None
    try:
        status = api('daemon/status')
    except URLError as exc:
        if isinstance(exc, HTTPError) or not isinstance(exc.reason, ConnectionRefusedError):
            raise
        log = ROOT / 'runtime' / 'controls-service.log'
        log.parent.mkdir(exist_ok=True)
        with log.open('a') as out:
            proc = sdk('python', str(ROOT/'desktop_daemon.py'), '--desktop-app-daemon', '--no-media', '--no-wake-up-on-start', '--fastapi-host', '127.0.0.1', stdout=out, stderr=out, start_new_session=True)
        status = {}
    if status.get('state') in ('stopped', 'not_initialized'):
        service_job('daemon/start?wake_up=false')
    for _ in range(90):
        if status.get('state') == 'running':
            return 'Connected to the motor service.'
        if status.get('state') == 'error':
            raise RuntimeError(status.get('error') or 'Motor service reported a startup error.')
        if proc and proc.poll() is not None:
            raise RuntimeError('Motor service exited. Open Service log for details.')
        time.sleep(.5)
        try:
            status = api('daemon/status')
        except URLError:
            if proc is None:
                raise
    raise RuntimeError('Motor service did not become ready. Check power and USB.')


def turn_off():
    try:
        active = api('apps/current-app-status')
        if active and active.get('state') in ('starting', 'running'):
            api('apps/stop-current-app', 'POST', timeout=30)
    except (OSError, ValueError) as exc:
        print(f'Could not confirm app stop: {exc}. Continuing with motor shutdown.', file=sys.stderr)
    service_job('daemon/stop?goto_sleep=true')
    status = api('daemon/status')
    if status.get('state') != 'stopped' or status.get('error'):
        raise RuntimeError(status.get('error') or 'Motor service did not report stopped.')


def watch_exit(stream):
    # Only the GUI owns the write end. EOF also arrives after a fatal signal.
    starting = False
    while flag := stream.read(1):
        starting = flag == b'S'
    deadline = time.monotonic() + 60
    while True:
        try:
            status = api('daemon/status')
            if status['state'] == 'stopped' and not status.get('error'):
                return
            if status['state'] not in ('starting', 'stopping'):
                turn_off()
                return
            detail = status['state']
        except URLError as exc:
            detail = str(exc)
            if isinstance(exc.reason, ConnectionRefusedError) and not starting:
                # Give a temporarily unavailable daemon a second chance.
                deadline = min(deadline, time.monotonic() + 3)
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            detail = str(exc)
        if time.monotonic() >= deadline:
            raise RuntimeError('Could not confirm Reachy shutdown: ' + detail)
        time.sleep(.5)


def command(action):
    if action == 'Connect':
        return start_service()
    if action == 'Turn off':
        turn_off()
        return 'Motor service off. Select Turn on to wake Reachy.'
    if action == 'Turn on':
        start_service()
        action = 'Wake up'
    if action == 'Wake up':
        api('motors/set_mode/enabled', 'POST')
    if action in ('Wake up', 'Sleep'):
        route = 'wake_up' if action == 'Wake up' else 'goto_sleep'
        move = api('move/play/' + route, 'POST')
        for _ in range(60):
            time.sleep(0.4)
            if move not in api('move/running'):
                return action + ' request finished.'
        raise RuntimeError('The movement is still running.')
    if action != 'Wiggle antennas':
        raise ValueError(f'Unknown robot action: {action}')
    proc = sdk('python', 'examples/wiggle_antennas.py', stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    output, _ = proc.communicate()
    if proc.returncode:
        raise RuntimeError(output.strip().splitlines()[-1])
    return output.strip().splitlines()[-1]

def main(exit_monitor):
    window = tk.Tk(className='ReachyMiniControls')
    window.iconphoto(True, tk.PhotoImage(file=str(APP_DIR / 'assets/reachy-mini-controls.png')))
    window.title('Reachy Mini Controls')
    from desktop_shell import build_shell
    from desktop_viewer import add_viewer
    account_status = tk.StringVar(value='Checking sign-in…')
    frame, book, finish_navigation = build_shell(window, account_status)
    from desktop_media import add_media
    media = ttk.Frame(book, padding=12)
    book.add(media, text='Camera & audio')
    set_viewer_camera = add_media(media)
    add_viewer(frame, set_viewer_camera)
    ttk.Label(frame, text='Reachy Mini Lite', style='Title.TLabel').pack(anchor='w', pady=(12, 2))
    connection = tk.StringVar(value='Checking USB and motor service…')
    ttk.Label(frame, textvariable=connection, style='Muted.TLabel', wraplength=345).pack(anchor='w')
    message = tk.StringVar(value='Turn on starts the motor service and wakes Reachy.')
    message_box(frame, message)
    buttons = {}
    results = queue.Queue()
    busy = False
    service_running = False
    snapshots = queue.Queue()
    def update_buttons():
        for name, button in buttons.items():
            enabled = not busy and (name in ('Turn on', 'Connect') or service_running)
            button.state(['!disabled'] if enabled else ['disabled'])
    def monitor():
        def read():
            devices = usb_devices()
            try:
                state = api('daemon/status')
                mode = (state.get('backend_status') or {}).get('motor_control_mode')
                desc = state['state'] + (' · motors ' + mode if mode else '')
                if state.get('mockup_sim_enabled') or state.get('simulation_enabled'):
                    desc += ' · simulation'
                running = state['state'] == 'running'
            except (OSError, ValueError, KeyError):
                desc, running = 'offline', False
            snapshots.put((devices, desc, running))
        threading.Thread(target=read, daemon=True).start()
        def display():
            nonlocal service_running
            if snapshots.empty():
                frame.after(100, display)
                return
            devices, desc, service_running = snapshots.get()
            connection.set((' · '.join(devices) or 'No Reachy USB devices detected') + '\nService: ' + desc)
            update_buttons()
            frame.after(2000, monitor)
        display()
    def run(action):
        nonlocal busy
        busy = True
        for button in buttons.values():
            button.state(['disabled'])
        message.set(action + '…')
        def worker():
            starting = action in ('Turn on', 'Connect')
            try:
                if starting:
                    exit_monitor.write(b'S')
                results.put((True, command(action)))
                if starting:
                    exit_monitor.write(b'D')
            except Exception as exc:
                results.put((False, str(exc)))
        threading.Thread(target=worker, daemon=True).start()
        def poll():
            nonlocal busy, service_running
            try:
                ok, detail = results.get_nowait()
            except queue.Empty:
                window.after(100, poll)
                return
            message.set(detail)
            busy = False
            if ok:
                service_running = action != 'Turn off'
            update_buttons()
        poll()
    actions = ttk.Frame(frame)
    actions.pack(fill='x')
    for col in range(2):
        actions.columnconfigure(col, weight=1, uniform='commands')
    for idx, name in enumerate(('Turn on', 'Turn off', 'Connect', 'Sleep', 'Wiggle antennas')):
        button = ttk.Button(actions, text=name, command=lambda action=name: run(action),
                            style='Primary.TButton' if name == 'Turn on' else 'TButton')
        button.grid(row=idx//2, column=idx%2, padx=3, pady=3, sticky='ew')
        buttons[name] = button
        if name not in ('Connect', 'Turn on'):
            button.state(['disabled'])
    def show_log():
        popup = tk.Toplevel(window)
        popup.title('Reachy motor service log')
        output = tk.Text(popup, width=85, height=20, wrap='word')
        output.pack(fill='both', expand=True)
        def refresh():
            path = ROOT/'runtime'/'controls-service.log'
            try:
                with path.open('rb') as stream:
                    stream.seek(max(0, path.stat().st_size - 24000))
                    content = stream.read().decode(errors='replace')
            except FileNotFoundError:
                content = 'No launcher log yet. If you started Motors in a terminal, its output appears there.'
            output.configure(state='normal')
            output.delete('1.0','end')
            output.insert('end',content)
            output.see('end')
            output.configure(state='disabled')
            popup.after(2000,refresh)
        refresh()
    ttk.Button(actions,text='Service log',command=show_log).grid(row=2,column=1,padx=3,pady=3,sticky='ew')
    monitor()
    from desktop_library import add_library, add_pose
    add_pose(book)
    add_library(book, 'Moves')
    add_library(book, 'Apps')
    from desktop_settings import add_settings
    add_settings(book, account_status)
    finish_navigation()
    window.mainloop()

def launch():
    log = ROOT / 'runtime' / 'controls-service.log'
    log.parent.mkdir(exist_ok=True)
    with log.open('a') as output:
        guard = subprocess.Popen([sys.executable, __file__, '--watch-exit'],
                                 stdin=subprocess.PIPE, bufsize=0, stdout=output,
                                 stderr=output, start_new_session=True)
    try:
        main(guard.stdin)
    finally:
        guard.stdin.close()


if __name__ == '__main__':
    if sys.argv[1:] == ['--watch-exit']:
        watch_exit(sys.stdin.buffer)
    else:
        launch()
