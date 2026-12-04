"""Display microphone-array metadata while the user has the meter open."""
import json
import math
from pathlib import Path
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from desktop_paths import SDK_ROOT as ROOT


def arrow_tip(angle):
    return 110 - 65 * math.cos(angle), 76 - 62 * math.sin(angle)


def add_direction(panel):
    control = ttk.Frame(panel)
    control.pack(fill='x')
    message = tk.StringVar(value='')
    canvas = tk.Canvas(control, width=220, height=99, highlightthickness=0)
    canvas.create_arc(45,14,175,138,start=0,extent=180,style='arc',outline='#78858a')
    for x,y,text in ((37,86,'Left'),(110,8,'Front'),(182,86,'Right')):
        canvas.create_text(x,y,text=text,tags='ink',fill=ttk.Style(panel).lookup('Muted.TLabel','foreground'))
    pointer = canvas.create_line(110,76,110,20,arrow='last',width=3,tags='accent',fill=ttk.Style(panel).lookup('Online.TLabel','foreground'),state='hidden')
    events = queue.Queue()
    proc = None
    def stop():
        nonlocal proc
        if proc is None:
            return
        old, proc = proc, None
        old.stdin.close()
        button.configure(text='Show sound direction')
        canvas.pack_forget()
        message.set('')

    def toggle():
        nonlocal proc
        if proc is not None:
            stop()
            return
        try:
            proc = subprocess.Popen([str(ROOT/'env/bin/python'),str(ROOT/'microphone_direction.py')],
                                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        except OSError as exc:
            message.set(str(exc))
            return
        current = proc
        button.configure(text='Close sound direction')
        canvas.itemconfigure(pointer,state='hidden')
        canvas.pack()
        message.set('Opening Reachy microphone array…')
        def read():
            try:
                for line in current.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    events.put((current,event))
            finally:
                current.stdout.close()
                current.wait()
                events.put((current,{'end':True}))
        threading.Thread(target=read,daemon=True).start()

    def refresh():
        while not events.empty():
            sender,record = events.get_nowait()
            if sender is not proc:
                continue
            if 'error' in record or 'end' in record:
                stop()
                message.set(record.get('error','Microphone monitor stopped.'))
            elif record.get('speech') and record.get('angle') is not None:
                angle = record['angle']
                canvas.coords(pointer,110,76,*arrow_tip(angle))
                canvas.itemconfigure(pointer,state='normal')
                message.set(f'Speech detected · {math.degrees(angle):.0f}°')
            else:
                canvas.itemconfigure(pointer,state='hidden')
                message.set('Waiting for speech…' if record.get('angle') is not None else 'Waiting for microphone data…')
        control.after(150,refresh)

    button = ttk.Button(control,text='Show sound direction',command=toggle)
    button.pack(fill='x',pady=2)
    ttk.Label(control,textvariable=message,wraplength=390).pack()
    control.bind('<Unmap>',lambda _:stop())
    refresh()
