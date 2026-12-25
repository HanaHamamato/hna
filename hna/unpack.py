import hashlib
import json
import lzma
import os
import shutil
import tempfile
from itertools import accumulate
from pathlib import Path

from .pack import magic, tail


class BadFile(Exception):
    pass


def read_index(file):
    size = os.fstat(file.fileno()).st_size
    if size < len(magic) + tail.size or file.read(len(magic)) != magic:
        raise BadFile("this isn't a .hna file")

    file.seek(size - tail.size)
    length, end = tail.unpack(file.read(tail.size))
    data_length = size - len(magic) - tail.size - length
    if end != magic or data_length < 0:
        raise BadFile("this file is damaged or cut off")

    file.seek(len(magic) + data_length)
    try:
        reader = lzma.LZMADecompressor()
        raw = reader.decompress(file.read(length), max_length=1 << 29)
        index = json.loads(raw)
        sizes = index["sizes"]
        for entry in index["files"]:
            if any(not 0 <= n < len(sizes) for n in entry["pieces"]):
                raise BadFile("this file is damaged")
            if sum(sizes[n] for n in entry["pieces"]) != entry["size"]:
                raise BadFile("this file is damaged")
            split_name(entry["name"])
        for folder in index["folders"]:
            split_name(folder)
    except (lzma.LZMAError, ValueError, KeyError, TypeError, AttributeError):
        raise BadFile("this file is damaged") from None

    return index, data_length


def split_name(name):
    parts = name.split("/")
    for part in parts:
        bad = part in ("", ".", "..") or "\0" in part
        if os.name == "nt":
            bad = bad or ":" in part or "\\" in part or part.endswith((".", " "))
        if bad:
            raise BadFile(f"unsafe file name inside: {name!r}")
    return parts


def expand(file, length, store, expected):
    reader = lzma.LZMADecompressor()
    written = 0
    file.seek(len(magic))

    with open(store, "wb") as out:
        while not reader.eof:
            chunk = b""
            if reader.needs_input:
                chunk = file.read(min(length, 1 << 16))
                length -= len(chunk)
                if not chunk:
                    raise BadFile("this file is damaged or cut off")
            try:
                data = reader.decompress(chunk, max_length=1 << 20)
            except lzma.LZMAError:
                raise BadFile("this file is damaged") from None
            written += len(data)
            if written > expected:
                raise BadFile("this file is damaged")
            out.write(data)

    if written != expected:
        raise BadFile("this file is damaged")


def write_files(store, out, index, progress):
    sizes = index["sizes"]
    starts = [0] + list(accumulate(sizes))
    total = sum(entry["size"] for entry in index["files"])
    done = 0

    for folder in index["folders"]:
        out.joinpath(*split_name(folder)).mkdir(parents=True, exist_ok=True)

    with open(store, "rb") as data:
        for entry in index["files"]:
            target = out.joinpath(*split_name(entry["name"]))
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise BadFile(f"two files want the same name: {entry['name']}")

            check = hashlib.blake2b(digest_size=20)
            with open(target, "wb") as file:
                for number in entry["pieces"]:
                    data.seek(starts[number])
                    piece = data.read(sizes[number])
                    check.update(piece)
                    file.write(piece)
                    done += len(piece)
                    if progress:
                        progress(done, total)

            if check.hexdigest() != entry["check"]:
                raise BadFile(f"{entry['name']} came out wrong, the file is damaged")
            os.utime(target, (entry["time"], entry["time"]))


def free_name(target):
    number = 2
    new = target
    while new.exists():
        stem = target.name if target.is_dir() else target.stem
        suffix = "" if target.is_dir() else target.suffix
        new = target.with_name(f"{stem} ({number}){suffix}")
        number += 1
    return new


def merge(source, target):
    if source.is_dir():
        target.mkdir(exist_ok=True)
        for child in source.iterdir():
            merge(child, target / child.name)
    else:
        os.replace(source, target)


def unpack(path, to=None, overwrite=False, progress=None):
    path = Path(path)
    dest = Path(to) if to else path.resolve().parent

    with open(path, "rb") as file:
        index, data_length = read_index(file)
        unique = sum(index["sizes"])
        dest.mkdir(parents=True, exist_ok=True)

        need = unique + sum(entry["size"] for entry in index["files"])
        free = shutil.disk_usage(dest).free
        if need > free:
            raise OSError(f"not enough space, needs {need >> 20} MB and you have {free >> 20} MB")

        with tempfile.TemporaryDirectory(dir=dest, prefix=".hna-") as temp:
            store = Path(temp) / "data"
            out = Path(temp) / "out"
            out.mkdir()
            expand(file, data_length, store, unique)
            write_files(store, out, index, progress)

            results = []
            for item in sorted(out.iterdir()):
                target = dest / item.name
                if overwrite:
                    merge(item, target)
                else:
                    target = free_name(target)
                    os.replace(item, target)
                results.append(target)

    return results


def contents(path):
    with open(path, "rb") as file:
        index, _ = read_index(file)
    return [(entry["name"], entry["size"]) for entry in index["files"]]
