"""Reachy Mini Lite desktop shell and appearance preferences."""
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import font, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from desktop_paths import APP_DIR

PALETTES = {
    'Dark': dict(panel='#232729', ink='#f1f4f2', muted='#b1bcb7', line='#41494a',
                 ground='#151819', accent='#91edbf', button='#303637', hover='#394340',
                 pressed='#46514d', selection='#365c4d', accent_hover='#b0f4d1',
                 stage='#1c2123'),
    'Light': dict(panel='#ffffff', ink='#172128', muted='#53616b', line='#bcc6cb',
                  ground='#f3f6f6', accent='#07694f', button='#e7edef', hover='#dae7e4',
                  pressed='#cbdad5', selection='#c0e6d7', accent_hover='#07573f',
                  stage='#e6eeef'),
}


def preference_file():
    base = os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config'
    return Path(base)/'reachy-mini-controls'/'theme'


def read_theme():
    try:
        name = preference_file().read_text().strip()
    except (OSError, UnicodeError):
        return 'Dark'
    return name if name in PALETTES else 'Dark'


def save_theme(name):
    path = preference_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as temp:
        try:
            temp.write(name + '\n')
            temp.close()
            os.replace(temp.name, path)
        finally:
            Path(temp.name).unlink(missing_ok=True)


def apply_theme(window, name):
    c = PALETTES[name]
    style = ttk.Style(window)
    if style.theme_use() != 'clam':
        style.theme_use('clam')
    family = font.nametofont('TkDefaultFont').actual('family')
    style.configure('.', background=c['panel'], foreground=c['ink'], bordercolor=c['line'],
                    lightcolor=c['line'], darkcolor=c['line'], troughcolor=c['ground'],
                    selectbackground=c['selection'], selectforeground=c['ink'])
    style.configure('TButton', background=c['button'], padding=(10, 7), relief='flat')
    style.map('TButton', background=[('pressed', c['pressed']), ('active', c['hover'])],
              foreground=[('disabled', c['muted'])])
    style.configure('Primary.TButton', background=c['accent'], foreground=c['ground'])
    style.map('Primary.TButton', background=[('disabled', c['button']), ('active', c['accent_hover'])],
              foreground=[('disabled', c['muted']), ('!disabled', c['ground'])])
    style.configure('View.Toolbutton', padding=(12,6), background=c['button'])
    style.map('View.Toolbutton', background=[('selected', c['accent']), ('active', c['hover'])],
              foreground=[('selected', c['ground']), ('!selected', c['ink'])])
    style.configure('Stage.TLabel', background=c['stage'])
    style.configure('Title.TLabel', font=(family, 19, 'bold'))
    style.configure('Heading.TLabel', font=(family, 14, 'bold'))
    style.configure('Muted.TLabel', foreground=c['muted'])
    style.configure('Online.TLabel', foreground=c['accent'])
    style.configure('TEntry', fieldbackground=c['ground'], insertcolor=c['ink'])
    style.configure('TCombobox', fieldbackground=c['ground'], arrowcolor=c['ink'])
    style.map('TCombobox', fieldbackground=[('readonly', c['ground'])], foreground=[('readonly', c['ink'])])
    for widget in ('TCheckbutton','TRadiobutton'):
        style.map(widget, background=[('active', c['panel'])], indicatorbackground=[('selected', c['accent'])])
    style.configure('Tools.TNotebook', borderwidth=0, tabmargins=0)
    style.layout('Tools.TNotebook.Tab', [])
    window.configure(background=c['ground'])
    for widget in ('Listbox', 'Text', 'Canvas'):
        window.option_add(f'*{widget}.background', c['ground'])
    for widget in ('Listbox', 'Text'):
        for key, value in [('foreground', c['ink']), ('selectBackground', c['selection']),
                           ('selectForeground', c['ink']), ('highlightBackground', c['line']),
                           ('insertBackground', c['ink'])]:
            window.option_add(f'*{widget}.{key}', value)


    # Option defaults apply to new Tk widgets. Refresh existing ones in place.
    def refresh(parent):
        for child in parent.winfo_children():
            if isinstance(child, (tk.Text, tk.Listbox)):
                child.configure(background=c['ground'], foreground=c['ink'],
                                selectbackground=c['selection'], selectforeground=c['ink'],
                                highlightbackground=c['line'])
                if isinstance(child, tk.Text):
                    child.configure(insertbackground=c['ink'])
            elif isinstance(child, tk.Canvas):
                child.configure(background=c['ground'])
                for tag, color in [('ink', 'muted'), ('accent', 'accent'), ('grid', 'line')]:
                    child.itemconfigure(tag, fill=c[color])
            refresh(child)
    refresh(window)


def build_shell(window):
    theme = tk.StringVar(window, value=read_theme())
    apply_theme(window, theme.get())
    window.geometry(f'{min(1140, window.winfo_screenwidth()-40)}x{min(760, window.winfo_screenheight()-90)}')
    notes = (APP_DIR / 'RELEASE_NOTES.txt').read_text(encoding='utf-8')
    header = ttk.Frame(window, padding=(12, 8))
    header.pack(fill='x')
    icon = tk.PhotoImage(file=str(APP_DIR/'assets/reachy-mini-controls.png')).subsample(7)
    brand = ttk.Label(header, image=icon, text=' Reachy Mini Lite', compound='left', style='Heading.TLabel')
    brand.image = icon
    brand.pack(side='left', padx=(0, 14))
    appearance = ttk.Frame(header)
    appearance.pack(side='right', padx=(8,0))
    ttk.Label(appearance, text='Theme').pack(side='left', padx=(0,4))
    picker = ttk.Combobox(appearance, textvariable=theme, values=('Dark', 'Light'),
                          state='readonly', width=6)
    picker.pack(side='left')
    def change_theme(_event):
        apply_theme(window, theme.get())
        try:
            save_theme(theme.get())
        except OSError as exc:
            messagebox.showwarning('Theme preference', f'Could not save your choice: {exc}', parent=window)
    picker.bind('<<ComboboxSelected>>', change_theme)
    nav = ttk.Frame(header)
    nav.pack(side='left', fill='x', expand=True)
    footer = ttk.Frame(window, padding=(10, 6))
    footer.pack(side='bottom', fill='x')
    power = ttk.Frame(footer)
    power.pack(side='left')
    notes_window = None

    def show_notes():
        nonlocal notes_window
        if notes_window is not None and notes_window.winfo_exists():
            notes_window.lift()
            notes_window.focus_set()
            return
        notes_window = tk.Toplevel(window)
        notes_window.title('Reachy Mini Lite — Release notes')
        notes_window.transient(window)
        body = ScrolledText(notes_window, width=60, height=22, wrap='word', padx=14, pady=12,
                            font='TkDefaultFont', borderwidth=0)
        body.pack(fill='both', expand=True)
        body.insert('1.0', notes)
        body.configure(state='disabled')
        ttk.Button(notes_window, text='Close', command=notes_window.destroy).pack(anchor='e', padx=10, pady=8)
        notes_window.bind('<Escape>', lambda _: notes_window.destroy())


    ttk.Button(footer, text='Release notes', command=show_notes).pack(side='right')
    ttk.Label(footer, text='v'+notes.splitlines()[0], style='Muted.TLabel').pack(side='right', padx=8)
    scroll = ttk.Scrollbar(window, orient='vertical')
    viewport = tk.Canvas(window, highlightthickness=0, yscrollcommand=scroll.set)
    scroll.configure(command=viewport.yview)
    scroll.pack(side='right', fill='y')
    viewport.pack(fill='both', expand=True)
    book = ttk.Notebook(viewport, style='Tools.TNotebook', takefocus=False)
    item = viewport.create_window(0, 0, window=book, anchor='nw')
    home = ttk.Frame(book, padding=10)
    book.add(home, text='Home')
    viewer = ttk.Frame(home, padding=10)
    inspector = ttk.Frame(home, padding=14)
    def layout(event):
        viewport.itemconfigure(item, width=event.width)
        wide = event.width >= 800
        home.columnconfigure(0, weight=3)
        home.columnconfigure(1, weight=1 if wide else 0)
        viewer.grid(row=0, column=0, sticky='new', padx=(0, 8 if wide else 0))
        inspector.grid(row=0 if wide else 1, column=1 if wide else 0, sticky='new')
    viewport.bind('<Configure>', layout)
    book.bind('<Configure>', lambda _: viewport.configure(scrollregion=viewport.bbox('all')))
    def wheel(event):
        if event.widget.winfo_toplevel()==window and event.widget.winfo_class() not in ('Text','Listbox','TCombobox'):
            viewport.yview_scroll(-1 if event.num==4 else 1, 'units')
    for event in ('<Button-4>', '<Button-5>'):
        window.bind(event, wheel, add='+')

    def finish_navigation():
        buttons = {}
        pages = {book.tab(page,'text'): page for page in book.tabs()}
        for idx, name in enumerate(('Home', 'Moves', 'Apps', 'Camera & audio', 'Pose', 'Settings')):
            page = pages[name]
            button = ttk.Button(nav, text=name, command=lambda p=page: book.select(p))
            button.grid(row=0, column=idx, padx=2)
            buttons[page] = button
        def wrap(event):
            cols = 6 if event.width >= 555 else 3 if event.width >= 260 else 2
            for i, button in enumerate(buttons.values()):
                button.grid_configure(row=i//cols, column=i%cols)
        nav.bind('<Configure>', wrap)
        def fit_page(_=None):
            page = book.nametowidget(book.select())
            height = page.winfo_reqheight()
            if height > 1 and str(book.cget('height')) != str(height):
                book.configure(height=height)
        for page in pages.values():
            book.nametowidget(page).bind('<Configure>', fit_page, add='+')
        def changed(_=None):
            current = book.select()
            for page, button in buttons.items():
                button.configure(style='Primary.TButton' if page==current else 'TButton')
            book.after_idle(fit_page)
            viewport.yview_moveto(0)
        book.bind('<<NotebookTabChanged>>',changed,add='+')
        book.select(home)
        changed()
    return viewer, inspector, power, book, finish_navigation
