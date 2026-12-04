#!/usr/bin/python3
import json
import queue
import subprocess
import sys
import threading
import time
import webbrowser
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

def streaming_status(state):
    if state.get('state') != 'running' or state.get('no_media'):
        return 'Offline'
    media = api('media/status')
    if media.get('released') or not media.get('available'):
        return 'Offline'
    central = api('hf-auth/central-robot-status', timeout=6)
    if not central.get('available'):
        return 'Sign in' if central.get('reason') in ('not_authenticated', 'token_invalid') else 'Unknown'
    for robot in central.get('robots') or []:
        local_id = state.get('hardware_id')
        remote_id = robot.get('hardwareId') or robot.get('hardware_id')
        if local_id and remote_id:
            matches = local_id == remote_id
        else:
            matches = bool(state.get('robot_name')) and state['robot_name'] == robot.get('robotName')
        if matches:
            return 'Online'
    return 'Offline'


def main(exit_monitor):
    window = tk.Tk(className='ReachyMiniControls')
    window.iconphoto(True, tk.PhotoImage(file=str(APP_DIR / 'assets/reachy-mini-controls.png')))
    window.title('Reachy Mini Lite')
    from desktop_shell import build_shell
    from desktop_viewer import add_viewer
    account_status = tk.StringVar(value='Checking sign-in…')
    viewer, frame, power, book, finish_navigation = build_shell(window)
    from desktop_media import add_media
    media = ttk.Frame(book, padding=12)
    book.add(media, text='Camera & audio')
    set_viewer_camera = add_media(media)
    add_viewer(viewer, set_viewer_camera)
    ttk.Label(frame, text='Reachy Mini Lite', style='Title.TLabel').pack(anchor='w', pady=(12, 2))
    ttk.Label(frame, textvariable=account_status, style='Muted.TLabel').pack(anchor='w', pady=(0,14))
    values = {}
    for name in ('USB', 'Daemon', 'Motors', 'Telepresence'):
        ttk.Separator(frame).pack(fill='x')
        row = ttk.Frame(frame, padding=(0,10))
        row.pack(fill='x')
        ttk.Label(row, text=name).pack(side='left')
        value = ttk.Label(row, text='Checking…', style='Muted.TLabel')
        value.pack(side='right', padx=(12,0))
        values[name] = value
    message = tk.StringVar()
    buttons = {}
    results = queue.Queue()
    busy = False
    service_running = False
    snapshots = queue.Queue()
    remote = 'Checking…'
    next_remote_check = 0.0
    def primary_action():
        if not service_running:
            run('Connect')
        elif remote == 'Online':
            webbrowser.open('https://huggingface.co/spaces/pollen-robotics/telepresence')
        else:
            book.select(settings_page)

    def update_buttons():
        label = 'Connect'
        if service_running:
            label = 'Open Telepresence' if remote == 'Online' else 'Telepresence settings'
        primary.configure(text=label)
        primary.state(['disabled'] if busy else ['!disabled'])
        for name, button in buttons.items():
            enabled = not busy and (name in ('Turn on', 'Connect') or service_running)
            button.state(['!disabled'] if enabled else ['disabled'])
    def monitor():
        def read():
            nonlocal next_remote_check
            devices = usb_devices()
            stream = remote
            try:
                state = api('daemon/status')
                daemon = state['state'].replace('_', ' ').capitalize()
                running = state['state'] == 'running'
                if state.get('mockup_sim_enabled') or state.get('simulation_enabled'):
                    daemon += ' · simulation'
                mode = (state.get('backend_status') or {}).get('motor_control_mode')
                motors = mode.replace('_', ' ').capitalize() if running and mode else 'Unavailable'
            except (OSError, ValueError, KeyError):
                daemon, motors, running = 'Unreachable', 'Unavailable', False
            if not running:
                stream, next_remote_check = 'Offline', 0.0
            elif time.monotonic() >= next_remote_check:
                try:
                    stream = streaming_status(state)
                except (OSError, ValueError, KeyError):
                    stream = 'Unknown'
                next_remote_check = time.monotonic() + 8
            snapshots.put((devices, daemon, motors, running, stream))
        threading.Thread(target=read, daemon=True).start()
        def display():
            nonlocal service_running, remote
            if snapshots.empty():
                frame.after(100, display)
                return
            devices, daemon, motors, service_running, remote = snapshots.get()
            usb = 'Connected' if 'Motor USB' in devices else ', '.join(devices) or 'Disconnected'
            for name, value in [('USB', usb), ('Daemon', daemon), ('Motors', motors), ('Telepresence', remote)]:
                positive = value.lower() in ('connected', 'running', 'enabled', 'online')
                values[name].configure(text=value, style='Online.TLabel' if positive else 'Muted.TLabel')
            update_buttons()
            frame.after(2000, monitor)
        display()
    def run(action):
        nonlocal busy
        busy = True
        for button in buttons.values():
            button.state(['disabled'])
        primary.state(['disabled'])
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
    primary = ttk.Button(frame, text='Connect', command=primary_action, style='Primary.TButton')
    primary.pack(fill='x', pady=(8,10))
    actions = ttk.Frame(frame)
    actions.pack(fill='x')
    for name in ('Turn on', 'Wiggle antennas', 'Sleep', 'Turn off'):
        parent = power if name in ('Sleep', 'Turn off') else actions
        button = ttk.Button(parent, text=name, command=lambda action=name: run(action))
        button.pack(side='left', padx=2)
        buttons[name] = button
        if name != 'Turn on':
            button.state(['disabled'])
    hint = ttk.Label(power, text='Turn off ends Telepresence.', style='Muted.TLabel')
    def footer_layout(event):
        if event.width >= 640:
            hint.pack(side='left', padx=10)
        else:
            hint.pack_forget()
    power.master.bind('<Configure>', footer_layout)
    message_box(frame, message)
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
    ttk.Button(frame,text='Service log',command=show_log).pack(anchor='w')
    from desktop_library import add_library, add_pose
    add_pose(book)
    add_library(book, 'Moves')
    add_library(book, 'Apps')
    from desktop_settings import add_settings
    add_settings(book, account_status)
    settings_page = next(page for page in book.tabs() if book.tab(page, 'text') == 'Settings')
    finish_navigation()
    monitor()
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
