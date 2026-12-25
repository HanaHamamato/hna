import argparse
import glob
import os
import sys

from .pack import pack
from .unpack import BadFile, contents, unpack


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


def progress(done, total):
    if total and sys.stderr.isatty():
        end = "\r" if done < total else "\r    \r"
        print(f"{done * 100 // total:3}%", end=end, file=sys.stderr, flush=True)


def stars(names):
    found = []
    for name in names:
        matches = [] if os.path.exists(name) else sorted(glob.glob(name))
        found += matches or [name]
    return found


def make_parser():
    parser = argparse.ArgumentParser(prog="hna", description="pack files into small .hna files")
    commands = parser.add_subparsers(dest="command", required=True)

    packing = commands.add_parser("pack", help="make a .hna file")
    packing.add_argument("files", nargs="+")
    packing.add_argument("-o", "--out", help="name of the .hna file")
    packing.add_argument("--fast", action="store_true", help="quicker, not as small")
    packing.add_argument("--overwrite", action="store_true")

    unpacking = commands.add_parser("unpack", help="get the files back")
    unpacking.add_argument("file")
    unpacking.add_argument("-to", "--to", help="folder to put them in")
    unpacking.add_argument("--overwrite", action="store_true")

    listing = commands.add_parser("list", help="see what's inside")
    listing.add_argument("file")
    return parser


def main(args=None):
    args = make_parser().parse_args(args)
    try:
        if args.command == "pack":
            result = pack(stars(args.files), args.out, args.fast, args.overwrite, progress)
            print(f"{result.path}: {story(result.original, result.packed)}")
        elif args.command == "unpack":
            for item in unpack(args.file, args.to, args.overwrite, progress):
                print(item)
        else:
            for name, size in contents(args.file):
                print(f"{nice(size):>10}  {name}")
    except FileNotFoundError as error:
        message = f"can't find {error.filename}" if error.filename else error
        print(f"hna: {message}", file=sys.stderr)
        return 1
    except (BadFile, OSError, ValueError) as error:
        print(f"hna: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
