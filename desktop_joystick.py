"""Spring-centered head controller for the Pose tab."""
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk


def stick_position(x, y, radius):
    length = max(radius, math.hypot(x, y))
    return x / length, y / length


def drive(read_stick, released, request):
    state = request('state/full')
    if released.is_set():
        return
    if state['control_mode'] != 'enabled':
        raise RuntimeError('Wake Reachy in the Robot tab first.')
    origin = state['head_pose']
    offset = [0., 0.]
    moved = False
    while True:
        returning = released.is_set()
        target = (0., 0.) if returning else read_stick()
        # Ramp each axis by at most 1.5 degrees per tick, including on release.
        for i,value in enumerate(target):
            goal = value * math.radians(15)
            offset[i] += max(-math.radians(1.5), min(math.radians(1.5), goal - offset[i]))
        if moved or any(offset):
            pose = dict(origin, yaw=origin['yaw']-offset[0], pitch=origin['pitch']+offset[1])
            result = request('move/set_target', 'POST', {'target_head_pose':pose})
            if result.get('status') != 'ok':
                raise RuntimeError('Another move is running. Try again after it finishes.')
            moved = True
        if returning and not any(offset):
            return
        time.sleep(.08)


def add_joystick(panel, status, buttons, request):
    ttk.Label(panel, text='Hold and drag to look around. Release to return.').pack(anchor='w')
    radius, center = 54, 68
    pad = tk.Canvas(panel, width=136, height=136, highlightthickness=0)
    pad.pack()
    pad.create_oval(14,14,122,122,outline='#768389',width=2)
    pad.create_line(14,68,122,68,tags='grid',fill=ttk.Style(panel).lookup('.', 'bordercolor'))
    pad.create_line(68,14,68,122,tags='grid',fill=ttk.Style(panel).lookup('.', 'bordercolor'))
    knob = pad.create_oval(59,59,77,77,tags='accent',fill=ttk.Style(panel).lookup('Online.TLabel','foreground'),outline='')
    position = (0., 0.)
    released = threading.Event()
    result = queue.Queue()
    active = False

    def draw(point):
        nonlocal position
        position = point
        x,y = [center + n*radius for n in point]
        pad.coords(knob,x-9,y-9,x+9,y+9)

    def drag(event):
        if active and not released.is_set():
            draw(stick_position(event.x-center,event.y-center,radius))

    def release(_event=None):
        if active:
            released.set()
            draw((0.,0.))

    def press(event):
        nonlocal active
        if active or any(b.instate(['disabled']) for b in buttons):
            return
        active = True
        released.clear()
        drag(event)
        for button in buttons:
            button.state(['disabled'])
        status.set('Head controller active.')
        def worker():
            try:
                drive(lambda:position,released,request)
                msg = 'Head controller released.'
            except Exception as exc:
                msg = str(exc)
            result.put(msg)
        threading.Thread(target=worker,daemon=True).start()
        def finish():
            nonlocal active
            if result.empty():
                pad.after(50,finish)
                return
            release()
            active = False
            status.set(result.get())
            for button in buttons:
                button.state(['!disabled'])
        finish()
    pad.bind('<ButtonPress-1>',press)
    pad.bind('<B1-Motion>',drag)
    pad.bind('<ButtonRelease-1>',release)
    pad.bind('<Unmap>',release)
    pad.bind('<Destroy>',lambda _:released.set())
