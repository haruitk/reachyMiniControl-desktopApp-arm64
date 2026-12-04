"""Selectable, read-only messages for desktop controls."""
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


def message_box(parent, variable, lines=2, *, show_copy=False):
    box = ttk.Frame(parent)
    box.pack(fill='x', pady=3)
    text = ScrolledText(box, height=lines, width=20, wrap='word', font='TkDefaultFont',
                        borderwidth=0, highlightthickness=0, exportselection=False)
    text.pack(side='left', fill='both', expand=True)
    if show_copy:
        def copy():
            box.clipboard_clear()
            box.clipboard_append(variable.get())
        ttk.Button(box, text='Copy', command=copy).pack(side='right', anchor='n', padx=(4, 0))

    def refresh(*_):
        message = variable.get()
        if text.get('1.0', 'end-1c') == message:
            return
        text.configure(state='normal')
        text.delete('1.0', 'end')
        text.insert('1.0', message)
        text.configure(state='disabled')
    text.configure(state='disabled')
    variable.trace_add('write', refresh)
    refresh()
