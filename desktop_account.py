"""Link the local robot daemon to a Hugging Face account via its OAuth API."""
import queue
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk
from urllib.parse import quote, urlsplit
import webbrowser

from desktop_library import request
from desktop_paths import SDK_ROOT


def telepresence_status():
    media = request('media/status')
    if media.get('no_media') or not media.get('available') or media.get('released'):
        return 'Telepresence offline · the daemon has no active WebRTC media server.'
    central = request('hf-auth/central-robot-status')
    if not central.get('available'):
        return 'Robot discovery unavailable · ' + str(central.get('reason', 'unknown'))
    return f"{len(central.get('robots') or [])} robot(s) visible on the signaling server."


def add_account(panel, book, account):
    group = ttk.LabelFrame(panel, text='Hugging Face', padding=8)
    group.pack(fill='x', pady=(0, 12))
    detail = tk.StringVar()
    ttk.Label(group, textvariable=account, style='Heading.TLabel', wraplength=430).pack(anchor='w')
    ttk.Label(group, textvariable=detail, wraplength=430).pack(anchor='w')
    bar = ttk.Frame(group)
    bar.pack(fill='x', pady=4)
    session = None
    signed_in = None
    busy = False
    buttons = {}

    def sync():
        pending = session is not None
        enabled = {'login': not pending and not signed_in,
                   'logout': not pending and signed_in is True,
                   'cancel': pending, 'refresh': not pending}
        for key, button in buttons.items():
            button.state(['!disabled'] if enabled[key] and not busy else ['disabled'])

    def action(kind):
        nonlocal busy, session, signed_in
        if busy:
            return
        busy = True
        sync()
        if kind == 'login':
            account.set('Opening Hugging Face sign-in…')
            detail.set('')
        result = queue.Queue()
        def worker():
            try:
                if kind == 'login':
                    data = request('hf-auth/oauth/start?use_localhost=true')
                    url = urlsplit(data['auth_url'])
                    if url.scheme != 'https' or url.netloc != 'huggingface.co' or url.path != '/oauth/authorize':
                        raise ValueError('Unexpected authorization URL from the daemon.')
                    if not webbrowser.open(data['auth_url']):
                        request('hf-auth/oauth/session/' + quote(data['session_id'], safe=''), 'DELETE')
                        raise RuntimeError('Could not open the default browser.')
                elif kind == 'poll':
                    data = request('hf-auth/oauth/status/' + quote(session[0], safe=''))
                elif kind == 'logout':
                    data = request('hf-auth/token', 'DELETE')
                elif kind == 'cancel':
                    data = request('hf-auth/oauth/session/' + quote(session[0], safe=''), 'DELETE')
                elif kind == 'media':
                    data = telepresence_status()
                else:
                    data = request('hf-auth/status')
                result.put((True, data))
            except Exception as exc:
                result.put((False, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

        def finish():
            nonlocal busy, session, signed_in
            if result.empty():
                group.after(100, finish)
                return
            busy = False
            ok, data = result.get()
            retry = False
            check_media = False
            if ok and (kind == 'login' or (kind == 'poll' and data['status'] == 'pending')):
                if kind == 'login':
                    session = (data['session_id'], time.monotonic() + data.get('expires_in', 600))
                account.set('Waiting for browser approval…')
                detail.set('Approve in your browser, then return here. Controls checks automatically.')
                retry = True
            elif ok and (kind == 'refresh' or (kind == 'poll' and data['status'] == 'authorized')):
                session = None
                signed_in = kind == 'poll' or bool(data.get('is_logged_in'))
                username = data.get('username')
                if signed_in:
                    account.set(f'Signed in as @{username}' if username else 'Signed in to Hugging Face')
                    detail.set('Checking Telepresence availability…')
                    check_media = True
                else:
                    account.set('Signed out of Hugging Face')
                    detail.set('')
            elif ok and kind == 'media':
                detail.set(data)
            elif ok and kind == 'logout':
                signed_in = False
                account.set('Signed out of Hugging Face')
                detail.set('')
            elif ok and kind == 'cancel':
                session = None
                account.set('Sign-in cancelled')
                detail.set('')
            elif ok and kind == 'poll':
                session = None
                account.set('Sign-in did not complete')
                detail.set(data.get('message') or 'Select Sign in to try again.')
            else:
                if kind in ('poll', 'cancel') and session:
                    retry = True
                    detail.set('Could not reach the daemon. Retrying sign-in confirmation…')
                else:
                    if kind == 'login' or (kind == 'refresh' and signed_in is None):
                        account.set('Sign-in status unavailable')
                    detail.set(str(data))
            if retry:
                if time.monotonic() < session[1]:
                    ticket = session
                    group.after(1500, lambda: action('poll') if ticket == session else None)
                else:
                    session = None
                    account.set('Sign-in timed out')
                    detail.set('Select Refresh to check your account, or Sign in to try again.')
            sync()
            if check_media:
                action('media')
        group.after(100, finish)

    for key, label in [('login','Sign in'), ('logout','Sign out'), ('refresh','Refresh'), ('cancel','Cancel sign-in')]:
        buttons[key] = ttk.Button(bar,text=label,command=lambda k=key:action(k))
        buttons[key].pack(side='left')
    sync()
    group.after_idle(lambda: action('refresh'))
    mode_file = SDK_ROOT/'runtime'/'use-webrtc'
    streaming = tk.BooleanVar(value=mode_file.exists())
    def change_mode():
        if streaming.get():
            try:
                result = subprocess.run(['/bin/bash', '-c',
                    'source ./activate.sh && exec python telepresence_runtime.py'],
                    cwd=SDK_ROOT, capture_output=True, text=True, timeout=8)
                if result.returncode:
                    raise RuntimeError(result.stderr.strip() or 'WebRTC probe failed.')
                mode_file.parent.mkdir(exist_ok=True)
                mode_file.touch()
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                streaming.set(False)
                detail.set(str(exc))
                return
        else:
            try:
                mode_file.unlink(missing_ok=True)
            except OSError as exc:
                streaming.set(True)
                detail.set(str(exc))
                return
        detail.set('Saved. Restart the motor daemon process to apply the streaming setting.')
    ttk.Checkbutton(group, text='Use WebRTC on next daemon launch', variable=streaming,
                    command=change_mode).pack(anchor='w')
    links = ttk.Frame(group)
    links.pack(fill='x')
    ttk.Button(links,text='Create account',command=lambda:webbrowser.open('https://huggingface.co/join')).pack(side='left')
    ttk.Button(links,text='Open Telepresence',command=lambda:webbrowser.open(
        'https://huggingface.co/spaces/pollen-robotics/telepresence')).pack(side='left')
    ttk.Button(links,text='WebRTC setup',command=lambda:webbrowser.open(
        'https://huggingface.co/docs/reachy_mini/SDK/gstreamer-installation')).pack(side='left')
    book.bind('<<NotebookTabChanged>>',lambda _: action('refresh') if book.select()==str(panel) and not session else None,add='+')
