import os
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

from .cli import story
from .format import BadFile, WrongPassword, is_locked
from .pack import pack
from .unpack import contents, free_name, unpack


def show_folder(folder):
    if sys.platform == "win32":
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])


class Window:
    def __init__(self, title):
        self.root = tk.Tk()
        self.root.title("hna")
        self.root.resizable(False, False)
        self.percent = 0
        self.outcome = None

        frame = ttk.Frame(self.root, padding=20)
        frame.pack()
        ttk.Label(frame, text=title, wraplength=340).pack(anchor="w")
        self.bar = ttk.Progressbar(frame, length=340, maximum=100)
        self.bar.pack(pady=10)
        self.text = ttk.Label(frame, text="working...", wraplength=340)
        self.text.pack(anchor="w")
        self.buttons = ttk.Frame(frame)
        self.buttons.pack(anchor="e", pady=(10, 0))
        ttk.Button(self.buttons, text="close", command=self.root.destroy).pack(side="right")

    def progress(self, done, total):
        self.percent = done * 100 // total if total else 100

    def run(self, job):
        def work():
            try:
                self.outcome = (True, job(self.progress))
            except Exception as error:
                self.outcome = (False, error)

        threading.Thread(target=work, daemon=True).start()
        self.check()
        self.root.mainloop()
        return 0 if self.outcome and self.outcome[0] else 1

    def check(self):
        self.bar["value"] = self.percent
        if self.outcome is None:
            self.root.after(100, self.check)
            return

        worked, result = self.outcome
        if not worked:
            self.text["text"] = f"didn't work: {result}"
            return
        message, folder = result
        self.bar["value"] = 100
        self.text["text"] = message
        button = ttk.Button(self.buttons, text="open folder", command=lambda: show_folder(folder))
        button.pack(side="right", padx=(0, 5))


def ask_file():
    root = tk.Tk()
    root.withdraw()
    path = filedialog.askopenfilename(title="pick a .hna file", filetypes=[("hna files", "*.hna")])
    root.destroy()
    return path


def ask_password(path):
    root = tk.Tk()
    root.withdraw()
    text = "this file has a password:"
    while True:
        password = simpledialog.askstring("hna", text, show="*", parent=root)
        if not password:
            break
        try:
            contents(path, password)
            break
        except WrongPassword:
            text = "wrong password, try again:"
        except (BadFile, OSError):
            break
    root.destroy()
    return password


def open_window(path=None):
    path = path or ask_file()
    if not path:
        return 0
    path = Path(path).resolve()

    password = None
    if path.exists() and is_locked(path):
        password = ask_password(path)
        if not password:
            return 0

    def job(progress):
        made = unpack(path, progress=progress, password=password)
        names = ", ".join(item.name for item in made) or "nothing, it was empty"
        return f"done! you got: {names}", path.parent

    return Window(f"unpacking {path.name}").run(job)


def pack_window(source):
    source = Path(source).resolve()

    def job(progress):
        output = free_name(source.parent / f"{source.name}.hna")
        result = pack(source, output, progress=progress)
        return f"{result.path.name}: {story(result.original, result.packed)}", source.parent

    return Window(f"packing {source.name}").run(job)
