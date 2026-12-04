"""Manage the running robot's settings using its HTTP API."""
import json
from urllib.request import urlopen
from packaging.version import Version
import queue
import threading
from desktop_messages import message_box
import tkinter as tk
from tkinter import ttk

from desktop_library import request
from desktop_account import add_account


def check_sdk_version():
    current = request('daemon/status')['version']
    try:
        with urlopen('https://pypi.org/pypi/reachy-mini/json', timeout=8) as response:
            latest = json.load(response)['info']['version']
    except OSError:
        return f'Installed SDK {current}. The release server could not be reached.'
    if Version(latest) > Version(current):
        return f'SDK {latest} is available. Installed version: {current}.'
    return f'Installed SDK {current}. Latest PyPI release: {latest}.'


def add_settings(book, account_status):
    panel = ttk.Frame(book, padding=14)
    book.add(panel, text='Settings')
    add_account(panel, book, account_status)
    name = tk.StringVar()
    startup = tk.StringVar()
    telemetry = tk.BooleanVar()
    version = tk.StringVar()
    status = tk.StringVar(value='Connect to the motor service to load settings.')
    ttk.Label(panel,textvariable=version).pack(anchor='w')
    ttk.Label(panel,text='Robot display name').pack(anchor='w',pady=(8,0))
    entry = ttk.Entry(panel,textvariable=name)
    entry.pack(fill='x')
    save_name = ttk.Button(panel,text='Save name')
    save_name.pack(anchor='w')
    ttk.Label(panel,text='App to start on first wake-up').pack(anchor='w',pady=(8,0))
    selector = ttk.Combobox(panel,textvariable=startup,state='readonly')
    selector.pack(fill='x')
    save_startup = ttk.Button(panel,text='Save startup app')
    save_startup.pack(anchor='w')
    choice = ttk.Checkbutton(panel,text='Share anonymous SDK usage data',variable=telemetry)
    choice.pack(anchor='w',pady=8)
    refresh = ttk.Button(panel,text='Reload settings')
    refresh.pack(anchor='w')
    check = ttk.Button(panel,text='Check SDK version for updates')
    check.pack(anchor='w')
    message_box(panel, status)
    loaded = False
    env_disabled = False
    busy = False
    previous_choice = False

    def sync():
        refresh.state(['disabled'] if busy else ['!disabled'])
        check.state(['disabled'] if busy else ['!disabled'])
        for widget in (entry,save_name,selector,save_startup,choice):
            widget.state(['!disabled'] if loaded and not busy else ['disabled'])
        if env_disabled:
            choice.state(['disabled'])

    def run(action):
        nonlocal busy
        if busy:
            return
        new_name, app, enabled = name.get().strip(), startup.get(), telemetry.get()
        if action == 'name' and not 1 <= len(new_name) <= 64:
            status.set('Use a robot name between 1 and 64 characters.')
            return
        busy = True
        sync()
        status.set('Checking releases…' if action == 'updates' else 'Contacting Reachy…')
        result = queue.Queue()
        def worker():
            try:
                if action == 'load':
                    data = (request('daemon/status'), request('daemon/robot-name'),
                            request('apps/startup-app'), request('apps/list-available/installed'),
                            request('telemetry'))
                elif action == 'name':
                    data = request('daemon/robot-name','POST',{'name':new_name})
                elif action == 'startup':
                    data = request('apps/startup-app','PUT',{'startup_app':app if app != '(None)' else None})
                elif action == 'telemetry':
                    data = request('telemetry','PUT',{'enabled':enabled})
                else:
                    data = check_sdk_version()
                result.put((True,data))
            except Exception as exc:
                result.put((False,str(exc)))
        threading.Thread(target=worker,daemon=True).start()

        def finish():
            nonlocal busy,loaded,env_disabled,previous_choice
            if result.empty():
                panel.after(80,finish)
                return
            ok,data = result.get()
            busy = False
            if not ok:
                if action == 'telemetry':
                    telemetry.set(previous_choice)
                if action == 'load':
                    loaded = False
                status.set(data)
            elif action == 'load':
                daemon,robot,configured,installed,prefs = data
                version.set('Reachy Mini Lite · SDK ' + str(daemon.get('version','unknown')))
                name.set(robot.get('name') or '')
                selector.configure(values=['(None)'] + sorted(a['name'] for a in installed))
                startup.set(configured['startup_app'] or '(None)')
                env_disabled = prefs['disabled_by_env']
                previous_choice = prefs['enabled']
                telemetry.set(previous_choice and not env_disabled)
                loaded = True
                status.set('Telemetry is disabled by the environment.' if env_disabled else 'Settings loaded.')
            elif action == 'updates':
                status.set(data)
            else:
                if action == 'name':
                    name.set(data['name'])
                elif action == 'startup':
                    startup.set(data['startup_app'] or '(None)')
                else:
                    previous_choice = data['enabled']
                    telemetry.set(previous_choice and not data['disabled_by_env'])
                status.set('Saved.')
            sync()
        finish()
    for widget,action in [(refresh,'load'),(check,'updates'),(choice,'telemetry'),
                          (save_name,'name'),(save_startup,'startup')]:
        widget.configure(command=lambda a=action:run(a))
    sync()
    book.bind('<<NotebookTabChanged>>',lambda _:run('load') if book.select()==str(panel) and not loaded else None,add='+')
