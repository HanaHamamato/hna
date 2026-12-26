import sys
from pathlib import Path

base = r"Software\Classes"


def program():
    here = Path(sys.executable)
    if getattr(sys, "frozen", False):
        quiet = here.with_name("hna-window.exe")
        return f'"{quiet if quiet.exists() else here}"'
    quiet = here.with_name("pythonw.exe")
    return f'"{quiet if quiet.exists() else here}" -m hna'


def entries():
    run = program()
    return {
        r".hna": {"": "hna.file"},
        r"hna.file": {"": "HNA file"},
        r"hna.file\shell\open\command": {"": f'{run} open "%1"'},
        r"Directory\shell\hna": {"": "Compress to .hna"},
        r"Directory\shell\hna\command": {"": f'{run} window-pack "%1"'},
        r"*\shell\hna": {"": "Compress to .hna"},
        r"*\shell\hna\command": {"": f'{run} window-pack "%1"'},
    }


def registry():
    try:
        import winreg
    except ImportError:
        raise RuntimeError("this only works on windows") from None
    return winreg


def refresh():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)


def install():
    winreg = registry()
    for key, values in entries().items():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{base}\\{key}") as handle:
            for name, value in values.items():
                winreg.SetValueEx(handle, name, 0, winreg.REG_SZ, value)
    refresh()


def remove():
    winreg = registry()
    keys = [r".hna", r"hna.file\shell\open\command", r"hna.file\shell\open", r"hna.file\shell",
            r"hna.file", r"Directory\shell\hna\command", r"Directory\shell\hna",
            r"*\shell\hna\command", r"*\shell\hna"]
    for key in keys:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, f"{base}\\{key}")
        except FileNotFoundError:
            pass
    refresh()
