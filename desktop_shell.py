"""Responsive two-column shell for the Reachy desktop tools."""
import tkinter as tk
from tkinter import font, ttk
from tkinter.scrolledtext import ScrolledText

from desktop_paths import APP_DIR

PAPER = '#ffffff'
INK = '#1d1d1f'
MUTED = '#62646d'
LINE = '#dedfe4'
GROUND = '#f4f4f6'


def apply_theme(window):
    family = font.nametofont('TkDefaultFont').actual('family')
    style = ttk.Style(window)
    style.theme_use('clam')
    style.configure('.', background=PAPER, foreground=INK, font='TkDefaultFont',
                    bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
    style.configure('TButton', padding=(9, 6), background='#f5f5f7', relief='flat')
    style.map('TButton', background=[('pressed', '#dedee4'), ('active', '#eaeaf0')],
              foreground=[('disabled', '#868690')])
    style.configure('Primary.TButton', background=INK, foreground=PAPER)
    style.map('Primary.TButton', background=[('disabled', '#d3d4da'), ('active', '#38383e')],
              foreground=[('disabled', '#55565d')])
    style.configure('Title.TLabel', font=(family, 18, 'bold'))
    style.configure('Heading.TLabel', font=(family, 14, 'bold'))
    style.configure('Muted.TLabel', foreground=MUTED)
    style.configure('Tools.TNotebook', borderwidth=0, tabmargins=0)
    style.layout('Tools.TNotebook.Tab', [])
    style.configure('TEntry', fieldbackground=PAPER)
    window.option_add('*Listbox.background', PAPER)
    window.option_add('*Listbox.foreground', INK)
    window.option_add('*Listbox.selectBackground', '#34343c')
    window.option_add('*Listbox.selectForeground', PAPER)
    window.option_add('*Listbox.highlightThickness', 1)
    window.option_add('*Listbox.highlightBackground', LINE)


def build_shell(window, account_status):
    apply_theme(window)
    window.geometry(f'{min(1060, window.winfo_screenwidth()-40)}x{min(760, window.winfo_screenheight()-90)}')
    notes = (APP_DIR / 'RELEASE_NOTES.txt').read_text(encoding='utf-8')
    version = notes.splitlines()[0]
    header = ttk.Frame(window, padding=(16, 8))
    header.pack(fill='x')
    ttk.Label(header, text=f'Reachy Mini Controls  v{version}', style='Heading.TLabel').pack(side='left')
    ttk.Label(header, textvariable=account_status, style='Muted.TLabel').pack(side='left', padx=12)
    notes_window = None

    def show_notes():
        nonlocal notes_window
        if notes_window is not None and notes_window.winfo_exists():
            notes_window.lift()
            notes_window.focus_set()
            return
        notes_window = tk.Toplevel(window)
        notes_window.title('Reachy Mini Controls — Release notes')
        notes_window.transient(window)
        body = ScrolledText(notes_window, width=60, height=22, wrap='word', padx=14, pady=12,
                            font='TkDefaultFont', background=PAPER, foreground=INK, borderwidth=0)
        body.pack(fill='both', expand=True)
        body.insert('1.0', notes)
        body.configure(state='disabled')
        ttk.Button(notes_window, text='Close', command=notes_window.destroy).pack(anchor='e', padx=10, pady=8)
        notes_window.bind('<Escape>', lambda _: notes_window.destroy())

    ttk.Button(header, text='Release notes', command=show_notes).pack(side='right')
    viewport = tk.Canvas(window, bg=GROUND, highlightthickness=0)
    scroll = ttk.Scrollbar(window, orient='vertical', command=viewport.yview)
    scroll.pack(side='right', fill='y')
    viewport.pack(fill='both', expand=True)
    viewport.configure(yscrollcommand=scroll.set)
    content = tk.Frame(viewport, bg=GROUND)
    item = viewport.create_window(0, 0, window=content, anchor='nw')
    robot = ttk.Frame(content, padding=16)
    tools = ttk.Frame(content, padding=16)
    wide = None

    def layout(event):
        nonlocal wide
        viewport.itemconfigure(item, width=event.width)
        split = event.width >= 815
        if wide != split:
            wide = split
            content.columnconfigure(0, weight=2 if split else 1)
            content.columnconfigure(1, weight=3 if split else 0)
            robot.grid(row=0, column=0, sticky='new', padx=(12, 6 if split else 12), pady=12)
            tools.grid(row=0 if split else 1, column=1 if split else 0, sticky='new',
                       padx=(6 if split else 12, 12), pady=(12 if split else 0, 12))

    viewport.bind('<Configure>', layout)
    content.bind('<Configure>', lambda _: viewport.configure(scrollregion=viewport.bbox('all')))
    def wheel(event):
        if event.widget.winfo_toplevel() == window and event.widget.winfo_class() not in ('Listbox', 'Text', 'TCombobox'):
            viewport.yview_scroll(-1 if event.num == 4 else 1, 'units')
    window.bind('<Button-4>', wheel, add='+')
    window.bind('<Button-5>', wheel, add='+')

    ttk.Label(tools, text='Controls', style='Title.TLabel').pack(anchor='w')
    navigation = ttk.Frame(tools)
    navigation.pack(fill='x', pady=(10, 14))
    ttk.Separator(tools).pack(fill='x')
    title = tk.StringVar()
    ttk.Label(tools, textvariable=title, style='Heading.TLabel').pack(anchor='w', pady=(14, 0))
    book = ttk.Notebook(tools, style='Tools.TNotebook', takefocus=False)
    book.pack(fill='both', expand=True)
    def finish_navigation():
        pages = {book.tab(page, 'text'): page for page in book.tabs()}
        buttons = {}
        for idx, name in enumerate(('Apps', 'Camera & audio', 'Pose', 'Moves', 'Settings')):
            page = pages[name]
            button = ttk.Button(navigation, text=name, command=lambda target=page: book.select(target))
            button.grid(row=idx//3, column=idx%3, sticky='ew', padx=2, pady=2)
            navigation.columnconfigure(idx%3, weight=1, uniform='tools')
            buttons[page] = button
        def changed(_=None):
            active = book.select()
            title.set(book.tab(active, 'text'))
            for page, button in buttons.items():
                button.configure(style='Primary.TButton' if page == active else 'TButton')
        book.bind('<<NotebookTabChanged>>', changed, add='+')
        book.select(pages['Apps'])
        changed()
    return robot, book, finish_navigation
