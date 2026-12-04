"""Render local URDF visual meshes using the daemon's measured pose."""
import ctypes as ct
import json
import math
import queue
import struct
import threading
from pathlib import Path
from tkinter import BooleanVar, ttk
from urllib.request import urlopen
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageColor, ImageTk
from scipy.spatial.transform import Rotation

from desktop_paths import SDK_ROOT as ROOT
SDK = next((ROOT/'env/lib').glob('python*/site-packages/reachy_mini'))
MODEL = SDK / 'descriptions/reachy_mini/urdf'
STL = np.dtype([('normal','<f4',3),('vertices','<f4',(3,3)),('attribute','<u2')])
HEAD_HEIGHT = json.loads((SDK/'assets/kinematics_data.json').read_text())['head_z_offset']


def origin(element):
    m = np.eye(4)
    m[:3, 3] = np.fromstring(element.get('xyz', '0 0 0'), sep=' ')
    m[:3, :3] = Rotation.from_euler('xyz', np.fromstring(element.get('rpy','0 0 0'), sep=' ')).as_matrix()
    return m


class Model:
    def __init__(self):
        robot = ET.parse(MODEL/'robot.urdf')
        self.joints = {j.get('name'): j for j in robot.findall('joint')}
        self.parts = []
        self.draw = ct.CDLL(str(ROOT/'mesh_render.so')).draw
        self.draw.argtypes = [ct.c_int, ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_int] + [ct.c_void_p]*4 + [ct.c_float]
        self.draw.restype = None
        links = [('base','body_foot_3dprint'),('body','body_down_3dprint'),('head','xl_330'),
                 ('right','dc15_a01_horn_dummy_7'),('left','dc15_a01_horn_dummy_8')]
        self.rod_mounts = {}
        self.head_mounts = {}
        self.rod_bases = {}
        for i in range(1,7):
            links.append((f'arm{i}', self.joints[f'stewart_{i}'].find('child').get('link')))
            links.append((f'rod{i}', self.joints[f'passive_{i}_z'].find('child').get('link')))
            self.rod_mounts[i] = origin(self.joints[f'passive_{i}_x'].find('origin'))
            if i < 6:
                self.head_mounts[i] = origin(self.joints[f'closing_{i}_2_frame'].find('origin'))[:3,3]
            else:
                self.head_mounts[i] = np.linalg.inv(origin(self.joints['passive_7_z'].find('origin')))[:3,3]
            end_frame = f'closing_{i}_1_frame' if i < 6 else 'passive_7_x'
            axis = origin(self.joints[end_frame].find('origin'))[:3,3]
            self.rod_bases[i] = self.rod_basis(axis / np.linalg.norm(axis))
        geometry = {}
        for group, link in links:
            for v in robot.findall(f"link[@name='{link}']/visual"):
                mesh = v.find('geometry/mesh')
                if mesh is None:
                    continue
                name = Path(mesh.get('filename')).name
                if name not in geometry:
                    data = (MODEL/'assets'/name).read_bytes()
                    triangles = np.frombuffer(data, STL, count=struct.unpack_from('<I',data,80)[0], offset=84)
                    geometry[name] = (np.ascontiguousarray(triangles['vertices']), np.ascontiguousarray(triangles['normal']))
                color = np.fromstring(v.find('material/color').get('rgba'), sep=' ')[:3]*255
                shell = name.startswith(('body_top_', 'body_down_', 'head_front_', 'head_back_'))
                internal = name.startswith(('phs_', 'dc15_', 'bts2_', 'b3b_', 'stewart_link_ball'))
                self.parts.append((group, origin(v.find('origin')), *geometry[name], color.astype('f'),shell,internal))


    @staticmethod
    def rod_basis(axis):
        cross = np.cross(axis, [0,0,1] if abs(axis[2]) < .95 else [0,1,0])
        cross /= np.linalg.norm(cross)
        return np.column_stack((axis,cross,np.cross(axis,cross)))

    def joint(self, name, angle):
        j = self.joints[name]
        mat = origin(j.find('origin'))
        axis = np.fromstring(j.find('axis').get('xyz'), sep=' ')
        mat[:3,:3] = mat[:3,:3] @ Rotation.from_rotvec(axis*angle).as_matrix()
        return mat

    def render(self, state, azimuth=0.3, elevation=0.18, xray=False, background=(28,33,35)):
        head = np.array(state['head_pose']['m']).reshape(4,4).copy()
        head[2,3] += HEAD_HEIGHT
        head = head @ np.linalg.inv(origin(self.joints['head_frame'].find('origin')))
        right,left = state['antennas_position']
        transforms = dict(base=np.eye(4), body=self.joint('yaw_body',state['body_yaw']), head=head,
                          right=head@self.joint('right_antenna',right), left=head@self.joint('left_antenna',left))
        for i,angle in enumerate((state.get('head_joints') or [])[1:7], 1):
            arm = transforms['body'] @ self.joint(f'stewart_{i}', angle)
            transforms[f'arm{i}'] = arm
            rod = arm @ self.rod_mounts[i]
            end = head[:3,:3] @ self.head_mounts[i] + head[:3,3]
            direction = end - rod[:3,3]
            length = np.linalg.norm(direction)
            if length > 1e-6:
                rod[:3,:3] = self.rod_basis(direction/length) @ self.rod_bases[i].T
                transforms[f'rod{i}'] = rod
        a,e = azimuth,elevation
        camera = np.eye(4)
        camera[:3,:3] = [[math.sin(a),-math.cos(a),0],[-math.sin(e)*math.cos(a),-math.sin(e)*math.sin(a),math.cos(e)],
                          [math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)]]
        camera[:3,3] = -camera[:3,2]*.208
        rgb = np.full((332,440,3), background, dtype=np.uint8)
        depth = np.full(rgb.shape[:2], -np.inf, dtype='f')
        if xray:
            shell_rgb = rgb.copy()
            shell_depth = depth.copy()
        for group,local,vertices,normals,color,shell,internal in self.parts:
            if group not in transforms or (internal and not xray):
                continue
            layer, zbuf = (shell_rgb,shell_depth) if xray and shell else (rgb,depth)
            transform = (camera @ transforms[group] @ local).astype('f')
            self.draw(440,332,layer.ctypes.data,zbuf.ctypes.data,len(vertices),vertices.ctypes.data,
                      normals.ctypes.data,transform.ctypes.data,color.ctypes.data,700)
        if xray:
            visible = shell_depth > depth
            rgb[visible] = .22*shell_rgb[visible] + .78*rgb[visible]
        return Image.fromarray(rgb)


def add_viewer(parent, set_viewer_camera):
    panel = ttk.Frame(parent)
    panel.pack(fill='x')
    stage = ttk.Frame(panel, height=350)
    stage.pack(fill='x')
    canvas = ttk.Label(stage, anchor='center', style='Stage.TLabel')
    canvas.place(relwidth=1, relheight=1)
    def fit_stage(event):
        stage.configure(height=min(420, max(190, round(event.width*.68))))
    stage.bind('<Configure>', fit_stage)
    toolbar = ttk.Frame(panel)
    toolbar.pack(fill='x', pady=(6, 0))
    label = ttk.Label(toolbar, text='3D model', style='Muted.TLabel')
    label.pack(anchor='w', pady=(0,6))
    selectors = ttk.Frame(toolbar)
    selectors.pack(fill='x')
    xray = BooleanVar(value=False)
    xray_button = ttk.Checkbutton(selectors, text='X-ray', variable=xray)
    xray_button.pack(side='right')
    angle = ttk.Scale(panel, from_=-math.pi, to=math.pi, value=.3)
    ttk.Label(panel,text='Rotate view',style='Muted.TLabel').pack(anchor='w')
    angle.pack(fill='x')
    camera_enabled = BooleanVar(value=False)
    model_photo = None
    model_status = '3D model'
    camera_error = ''

    def change_view():
        nonlocal camera_error
        camera_error = ''
        enabled = camera_enabled.get()
        for control in (angle, xray_button):
            control.state(['disabled' if enabled else '!disabled'])
        canvas.image = None if enabled else model_photo
        canvas.configure(image=canvas.image or '')
        label.configure(text='Opening camera…' if enabled else model_status)
        set_viewer_camera(show_camera if enabled else None)

    def show_camera(image, error):
        nonlocal camera_error
        if error:
            camera_enabled.set(False)
            change_view()
            camera_error = error
            label.configure(text=error, wraplength=180)
            return
        width = max(1, stage.winfo_width())
        height = max(1, stage.winfo_height())
        factor = min(width / image.width, height / image.height)
        size = (max(1, round(image.width*factor)), max(1, round(image.height*factor)))
        canvas.image = ImageTk.PhotoImage(image.resize(size, Image.BILINEAR))
        canvas.configure(image=canvas.image)
        label.configure(text='Live camera')

    for name, enabled in [('Model', False), ('Live camera', True)]:
        ttk.Radiobutton(selectors, text=name, value=enabled, variable=camera_enabled,
                        style='View.Toolbutton', command=change_view).pack(side='left', padx=(0,3))
    def leave_view(event):
        if event.widget == panel and camera_enabled.get():
            camera_enabled.set(False)
            change_view()
    panel.bind('<Unmap>', leave_view)
    results = queue.Queue()
    model = None
    last = None
    neutral = {'head_pose': {'m': np.eye(4).tolist()}, 'antennas_position': [0, 0], 'body_yaw': 0}
    def fetch(a, cutaway, size, background):
        nonlocal model, last
        try:
            if model is None:
                model = Model()
            try:
                with urlopen('http://127.0.0.1:8000/api/state/full?use_pose_matrix=true&with_head_joints=true', timeout=1) as response:
                    state = json.load(response)
                live = True
            except (OSError, ValueError):
                state, live = neutral, False
            key = (state, a, cutaway, size, background)
            image = None
            if key != last:
                image = model.render(state, a, xray=cutaway, background=background).resize(size, Image.LANCZOS)
                last = key
            results.put((image, 'Live pose' if live else '3D model · offline', live))
        except Exception as exc:
            results.put((None, f'3D view unavailable · {exc}', False))

    def tick():
        if camera_enabled.get() or not panel.winfo_viewable():
            panel.after(300, tick)
            return
        factor = min(max(1, stage.winfo_width())/440, max(1, stage.winfo_height())/332)
        size = (max(1, round(440*factor)), max(1, round(332*factor)))
        color = ttk.Style(panel).lookup('Stage.TLabel', 'background')
        threading.Thread(target=fetch, args=(angle.get(), xray.get(), size, ImageColor.getrgb(color)), daemon=True).start()
        def poll():
            nonlocal model_photo, model_status
            if results.empty():
                panel.after(35, poll)
                return
            image, text, live = results.get()
            if image is not None:
                model_photo = ImageTk.PhotoImage(image)
            model_status = text
            if not camera_enabled.get():
                canvas.image = model_photo
                canvas.configure(image=model_photo or '')
                label.configure(text=camera_error or model_status)
            panel.after(140 if live else 800, tick)
        poll()
    tick()
