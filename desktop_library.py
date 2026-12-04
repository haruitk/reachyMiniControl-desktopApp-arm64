"""Desktop panels backed by the installed Reachy daemon API."""
import json
import math
import queue
import threading
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit, urlunsplit
import webbrowser
from desktop_messages import message_box
from desktop_catalog import load_catalog, page as catalog_page, SPACES
from urllib.request import Request, urlopen
import tkinter as tk
from tkinter import ttk, messagebox


def request(route, method='GET', data=None):
    req = Request('http://127.0.0.1:8000/api/' + route, method=method,
                  data=None if data is None else json.dumps(data).encode(),
                  headers={'Content-Type': 'application/json'})
    try:
        with urlopen(req, timeout=45) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(exc.read().decode(errors='replace') or str(exc)) from exc


def app_page(info):
    raw = (info.get('extra') or {}).get('custom_app_url')
    if not isinstance(raw, str):
        return None
    try:
        url = urlsplit(raw)
        port = url.port
        if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password:
            return None
        if url.hostname in ('0.0.0.0', '::'):
            return urlunsplit((url.scheme, '127.0.0.1' + (f':{port}' if port else ''), url.path, url.query, url.fragment))
        return raw
    except ValueError:
        return None


def app_action(action, app, progress):
    name = quote(app['name'], safe='')
    if action == 'Start':
        result = request('apps/start-app/' + name + '/no-evict', 'POST')
        return f"{app['name']}: {result['state']}"
    if action == 'Install':
        if not catalog_tags(app) and app.get('extra', {}).get('id'):
            info, _ = catalog_page(SPACES + '/' + quote(app['extra']['id'], safe='/'))
            app = {**app, 'extra': info}
        tags = catalog_tags(app)
        if 'reachy_mini_js_app' in tags and 'reachy_mini_python_app' not in tags:
            webbrowser.open(app['url'])
            return 'Opened this JavaScript app in your browser.'
        job = request('apps/install', 'POST', app)
    elif action in ('Remove', 'Update'):
        job = request('apps/' + action.lower() + '/' + name, 'POST')
    else:
        raise ValueError('Unknown app action.')
    while True:
        state = request('apps/job-status/' + job['job_id'])
        if state['status'] == 'done':
            return f"{action} finished for {app['name']}."
        if state['status'] == 'failed':
            raise RuntimeError('\n'.join(state['logs']) or 'App operation failed.')
        progress((state.get('logs') or [state['status']])[-1])
        time.sleep(1)


def running_app_panel(panel, book):
    text = tk.StringVar(value='Checking current app…')
    message_box(panel, text)
    url = None
    def open_page():
        if url:
            webbrowser.open(url)
    opener = ttk.Button(panel,text='Open running app',command=open_page)
    opener.state(['disabled'])
    opener.pack(anchor='w')
    def update():
        if book.select() != str(panel):
            panel.after(700,update)
            return
        result = queue.Queue()
        def get():
            try:
                daemon = request('daemon/status')
                media = ' · daemon streaming off' if daemon.get('no_media') else ''
                active = request('apps/current-app-status')
                if not active:
                    result.put(('No app running' + media,None))
                    return
                info = active['info']
                message = info['name'] + ' · ' + active['state'] + media
                if active.get('error'):
                    message += ' · ' + active['error']
                result.put((message,app_page(info) if active['state']=='running' else None))
            except Exception as exc:
                result.put((f'App status unavailable · {exc}',None))
        threading.Thread(target=get,daemon=True).start()
        def finish():
            nonlocal url
            if result.empty():
                panel.after(150,finish)
                return
            status,url = result.get()
            text.set(status)
            opener.state(['!disabled'] if url else ['disabled'])
            panel.after(2000,update)
        finish()
    update()


def catalog_tags(row):
    extra = row.get('extra') or {}
    card = extra.get('cardData') or extra.get('card_data') or {}
    tags = set()
    for values in (extra.get('tags'), card.get('tags')):
        if isinstance(values, list):
            tags.update(tag.strip() for tag in values if isinstance(tag, str) and tag.strip())
    return tags


def matches_catalog(row, search, category):
    tags = catalog_tags(row)
    searchable = ' '.join([row['name'], row.get('description') or '', *tags])
    return (category == 'All tags' or category in tags) and search.casefold() in searchable.casefold()


def add_library(book, kind):
    apps = kind == 'Apps'
    panel = ttk.Frame(book, padding=12)
    book.add(panel, text=kind)
    if apps:
        running_app_panel(panel, book)
    choices = ('Official', 'Community', 'Installed') if apps else ('Emotions', 'Dances')
    source = tk.StringVar(value=choices[0])
    selectors = []
    if apps:
        sections = ttk.Frame(panel)
        sections.pack(fill='x', pady=4)
        for name in choices:
            button = ttk.Radiobutton(sections, text=name, value=name, variable=source,
                                     command=lambda: reload(None))
            button.pack(side='left', padx=4)
            selectors.append(button)
    else:
        selector = ttk.Combobox(panel, state='readonly', textvariable=source, values=choices)
        selector.pack(fill='x')
        selectors.append(selector)
    search = tk.StringVar()
    ttk.Label(panel, text='Search').pack(anchor='w')
    ttk.Entry(panel, textvariable=search).pack(fill='x')
    category = tk.StringVar(value='All tags')
    if apps:
        tag_filter = ttk.Combobox(panel, state='readonly', textvariable=category, values=('All tags',))
        tag_filter.pack(fill='x')
    listing = tk.Listbox(panel, height=12, exportselection=False)
    listing.pack(fill='both', expand=True)
    status = tk.StringVar(value='Connect to the motor service, then select Load.')
    message_box(panel, status, lines=4, show_copy=apps)
    rows, shown = [], []
    def render(*_):
        listing.delete(0, 'end')
        shown[:] = [r for r in rows if matches_catalog(r, search.get(), category.get())]
        for row in shown:
            listing.insert('end', row['name'])
    search.trace_add('write', render)
    category.trace_add('write', render)
    actions = []
    def run(action):
        selected = listing.curselection()
        if action not in ('Load', 'Stop app') and not selected:
            status.set('Select an item first.')
            return
        row = shown[selected[0]] if selected else None
        if action in ('Install', 'Remove', 'Update') and not messagebox.askyesno(action, f"{action} {row['name']}?"):
            return
        section = source.get()
        dataset = 'pollen-robotics/reachy-mini-' + section.lower() + '-library'
        results = queue.Queue()
        progress = queue.Queue()
        def work():
            try:
                if action == 'Load':
                    if apps:
                        if section != 'Installed':
                            results.put(load_catalog(section))
                            return
                        items = request('apps/list-available/installed')
                    else:
                        items = [dict(name=n) for n in request('move/recorded-move-datasets/list/' + dataset)]
                    results.put((items, f'{len(items)} items'))
                else:
                    if action == 'Stop app':
                        request('apps/stop-current-app', 'POST')
                    elif apps:
                        detail = app_action(action, row, progress.put)
                        results.put((None,detail))
                        return
                    else:
                        request('move/play/recorded-move-dataset/' + dataset + '/' + quote(row['name'], safe=''), 'POST')
                    results.put((None, action + ' request accepted.'))
            except Exception as exc:
                results.put((None, str(exc)))
        status.set(action + '…')
        for widget in selectors:
            widget.state(['disabled'])
        for button in actions:
            button.state(['disabled'])
        threading.Thread(target=work, daemon=True).start()
        def finish():
            while not progress.empty():
                status.set(str(progress.get()))
            if results.empty():
                panel.after(120, finish)
                return
            items, detail = results.get()
            if items is not None:
                rows[:] = items
                if apps:
                    tags = sorted({tag for row in rows for tag in catalog_tags(row)}, key=str.casefold)
                    tag_filter.configure(values=('All tags', *tags))
                    if category.get() not in tags:
                        category.set('All tags')
                render()
            status.set(detail)
            for widget in selectors:
                widget.state(['!disabled'])
            for button in actions:
                button.state(['!disabled'])
                if apps and ((section == 'Installed' and button['text'] == 'Install') or
                             (section != 'Installed' and button['text'] in ('Start', 'Remove', 'Update'))):
                    button.state(['disabled'])
        finish()
    def reload(_):
        category.set('All tags')
        search.set('')
        rows.clear()
        render()
        run('Load')
    if not apps:
        selector.bind('<<ComboboxSelected>>', reload)
    bar = ttk.Frame(panel)
    bar.pack(fill='x')
    for label in (('Load', 'Install', 'Start', 'Stop app', 'Update', 'Remove') if apps else ('Load', 'Play')):
        button = ttk.Button(bar, text=label, width=8, command=lambda a=label: run(a))
        index = len(actions)
        button.grid(row=index//3, column=index%3, sticky='ew', padx=2, pady=2)
        bar.columnconfigure(index%3, weight=1)
        actions.append(button)
    if apps:
        ttk.Button(panel, text='Guide to building an app', command=lambda: webbrowser.open(
            'https://huggingface.co/docs/reachy_mini/SDK/apps')).pack(anchor='w')
    def first_show(event):
        if event.widget == panel:
            panel.unbind('<Map>', first_show_id)
            run('Load')
    first_show_id = panel.bind('<Map>', first_show, add='+')
    listing.bind('<<ListboxSelect>>', lambda _: status.set(shown[listing.curselection()[0]].get('description') or shown[listing.curselection()[0]]['name']) if listing.curselection() else None)


def add_pose(book):
    panel = ttk.Frame(book, padding=12)
    book.add(panel, text='Pose')
    status = tk.StringVar(value='Wake Reachy before applying a pose.')
    angles = {}
    for axis in ('roll', 'pitch', 'yaw'):
        angle = tk.DoubleVar()
        angles[axis] = angle
        tk.Scale(panel, label=axis.capitalize() + ' (degrees)', from_=-15, to=15,
                 orient='horizontal', variable=angle).pack(fill='x')
    def act(apply):
        values = {k: math.radians(v.get()) for k,v in angles.items()}
        results = queue.Queue()
        def work():
            try:
                state = request('state/full')
                pose = state['head_pose']
                if apply:
                    if state['control_mode'] != 'enabled':
                        raise RuntimeError('Wake Reachy in the Robot tab first.')
                    request('move/goto', 'POST', {'head_pose':dict(pose, **values), 'duration':1.2})
                    results.put('Pose requested.')
                else:
                    angles_text = ', '.join(f'{k} {math.degrees(pose[k]):.1f}°' for k in values)
                    results.put(f"{state['control_mode']} · {angles_text}")
            except Exception as exc:
                results.put(str(exc))
        for b in buttons:
            b.state(['disabled'])
        threading.Thread(target=work, daemon=True).start()
        def finish():
            if results.empty():
                panel.after(100, finish)
                return
            status.set(results.get())
            for b in buttons:
                b.state(['!disabled'])
        finish()
    buttons = []
    for label, apply in [('Read current pose', False), ('Apply head pose', True)]:
        b = ttk.Button(panel, text=label, command=lambda a=apply: act(a))
        b.pack(fill='x', pady=2)
        buttons.append(b)
    from desktop_joystick import add_joystick
    add_joystick(panel, status, buttons, request)
    ttk.Label(panel, textvariable=status, wraplength=420).pack()
