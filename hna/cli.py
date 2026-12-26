import argparse
import getpass
import glob
import os
import sys
import time

from .format import BadFile, is_locked
from .pack import pack, save
from .unpack import contents, unpack
from .versions import history


def nice(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            break
        size /= 1024
    else:
        unit = "TB"
    return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"


def story(original, packed):
    text = f"{nice(original)} to {nice(packed)}"
    if packed >= original:
        why = "too tiny to shrink" if original < 4096 else "probably compressed already"
        return f"{text}, no smaller ({why})"
    times = original / packed
    if times >= 2:
        return f"{text}, {times:.0f}x smaller"
    return f"{text}, {100 - packed * 100 / original:.0f}% smaller"


def say(text):
    if sys.stdout:
        print(text)


def progress(done, total):
    if total and sys.stderr and sys.stderr.isatty():
        end = "\r" if done < total else "\r    \r"
        print(f"{done * 100 // total:3}%", end=end, file=sys.stderr, flush=True)


def stars(names):
    found = []
    for name in names:
        matches = [] if os.path.exists(name) else sorted(glob.glob(name))
        found += matches or [name]
    return found


def new_password():
    first = getpass.getpass("password: ")
    if not first:
        raise ValueError("the password can't be empty")
    if getpass.getpass("again: ") != first:
        raise ValueError("those don't match")
    return first


def old_password(path):
    return getpass.getpass("password: ") if is_locked(path) else None


def make_parser():
    parser = argparse.ArgumentParser(prog="hna", description="pack files into small .hna files")
    commands = parser.add_subparsers(dest="command", required=True)

    for name, text in (("pack", "make a new .hna file"), ("save", "add a new version to a .hna file")):
        command = commands.add_parser(name, help=text)
        if name == "save":
            command.add_argument("file")
        command.add_argument("files", nargs="+")
        command.add_argument("--password", action="store_true", help="lock it with a password")
        command.add_argument("--fast", action="store_true", help="quicker, not as small")
        command.add_argument("--turbo", action="store_true", help="use more cores, a bit bigger")
        if name == "pack":
            command.add_argument("-o", "--out", help="name of the .hna file")
            command.add_argument("--overwrite", action="store_true")

    unpacking = commands.add_parser("unpack", help="get the files back")
    unpacking.add_argument("file")
    unpacking.add_argument("only", nargs="*", help="just these files or folders")
    unpacking.add_argument("-to", "--to", help="folder to put them in")
    unpacking.add_argument("--version", type=int)
    unpacking.add_argument("--overwrite", action="store_true")

    listing = commands.add_parser("list", help="see what's inside")
    listing.add_argument("file")
    listing.add_argument("--version", type=int)

    past = commands.add_parser("history", help="see the saved versions")
    past.add_argument("file")

    opening = commands.add_parser("open", help="unpack with a little window")
    opening.add_argument("file")

    windows = commands.add_parser("windows", help="right click and double click on windows")
    windows.add_argument("action", choices=["install", "remove"])

    window_pack = commands.add_parser("window-pack")
    window_pack.add_argument("path")
    return parser


def show(args):
    if args.command in ("pack", "save"):
        saving = args.command == "save"
        password = None
        if saving and os.path.exists(args.file):
            password = old_password(args.file)
            if args.password and not password:
                raise ValueError("this file has no password, pack a new one to add it")
        elif args.password:
            password = new_password()

        files = stars(args.files)
        if saving:
            result = save(args.file, files, password, args.fast, progress, args.turbo)
            say(f"{result.path}: saved version {result.version}, added {nice(result.added)}")
        else:
            result = pack(files, args.out, args.fast, args.overwrite, progress, password, args.turbo)
            say(f"{result.path}: {story(result.original, result.packed)}")

    elif args.command == "unpack":
        for item in unpack(args.file, args.to, args.overwrite, progress,
                           old_password(args.file), args.version, args.only):
            say(item)

    elif args.command == "list":
        for name, size in contents(args.file, old_password(args.file), args.version):
            say(f"{nice(size):>10}  {name}")

    elif args.command == "history":
        for version in history(args.file, old_password(args.file)):
            made = time.strftime("%Y-%m-%d %H:%M", time.localtime(version.made)) if version.made else "from 0.1"
            say(f"{version.number:3}  {made:16}  {version.files} files, "
                f"{nice(version.size)}, added {nice(version.added)}")

    elif args.command == "windows":
        from .windows import install, remove
        if args.action == "install":
            install()
            say("done. right click a folder, or double click a .hna file")
        else:
            remove()
            say("removed")


def main(args=None):
    args = list(sys.argv[1:] if args is None else args)
    frozen = getattr(sys, "frozen", False)

    if (frozen and not args) or (len(args) == 1 and args[0].lower().endswith(".hna")):
        from .window import open_window
        return open_window(args[0] if args else None)

    args = make_parser().parse_args(args)
    if args.command in ("open", "window-pack"):
        from .window import open_window, pack_window
        return open_window(args.file) if args.command == "open" else pack_window(args.path)

    try:
        show(args)
    except FileNotFoundError as error:
        message = f"can't find {error.filename}" if error.filename else error
        print(f"hna: {message}", file=sys.stderr)
        return 1
    except (BadFile, OSError, ValueError, RuntimeError) as error:
        print(f"hna: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        return 130
    return 0
