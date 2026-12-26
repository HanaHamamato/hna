import hashlib
import os
import shutil
import tempfile
from fnmatch import fnmatch
from pathlib import Path

from .format import read, read_block, split_name
from .versions import pick_version


def numbered(name, number, folder=False):
    stem, suffix = (name, "") if folder else os.path.splitext(name)
    return f"{stem} ({number}){suffix}"


def choose(files, folders, wanted):
    names = folders + [f["name"] for f in files]
    matches = []
    for want in wanted:
        want = want.replace("\\", "/").rstrip("/")
        found = [n for n in names if n == want or fnmatch(n, want)]
        if not found:
            found = [n for n in names if fnmatch(n.rsplit("/", 1)[-1], want)]
        if not found:
            raise ValueError(f"{want} isn't in there")
        matches += found

    picked = []
    taken = []
    for name in sorted(set(matches), key=lambda n: (n.count("/"), n)):
        if not any(name.startswith(parent + "/") for parent in taken):
            picked.append(name)
            if name in folders:
                taken.append(name)

    new_files = []
    new_folders = []
    used = set()
    for name in picked:
        is_folder = name in folders
        short = name.rsplit("/", 1)[-1]
        number = 2
        while short.lower() in used:
            short = numbered(name.rsplit("/", 1)[-1], number, is_folder)
            number += 1
        used.add(short.lower())

        if is_folder:
            new_folders.append(short)
            new_folders += [short + f[len(name):] for f in folders if f.startswith(name + "/")]
            new_files += [{**f, "name": short + f["name"][len(name):]}
                          for f in files if f["name"].startswith(name + "/")]
        else:
            new_files += [{**f, "name": short} for f in files if f["name"] == name]

    return new_files, new_folders


def expand(file, index, files, store):
    pieces = index["pieces"]
    needed = sorted({pieces[n][1] for f in files for n in f["pieces"]})
    starts = {}
    with open(store, "wb") as out:
        for number in needed:
            starts[number] = out.tell()
            out.write(read_block(file, index, number))
    return starts


def write_files(store, starts, out, pieces, files, folders, progress):
    total = sum(entry["size"] for entry in files)
    done = 0

    for folder in folders:
        out.joinpath(*split_name(folder)).mkdir(parents=True, exist_ok=True)

    with open(store, "rb") as data:
        for entry in files:
            target = out.joinpath(*split_name(entry["name"]))
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise ValueError(f"two files want the same name: {entry['name']}")

            check = hashlib.blake2b(digest_size=20)
            with open(target, "wb") as file:
                for number in entry["pieces"]:
                    _, block, spot, size = pieces[number]
                    data.seek(starts[block] + spot)
                    piece = data.read(size)
                    check.update(piece)
                    file.write(piece)
                    done += len(piece)
                    if progress:
                        progress(done, total)

            if check.hexdigest() != entry["check"]:
                raise ValueError(f"{entry['name']} came out wrong, the file is damaged")
            os.utime(target, ns=(entry["time"], entry["time"]))


def free_name(target):
    number = 2
    new = target
    while new.exists():
        new = target.with_name(numbered(target.name, number, target.is_dir()))
        number += 1
    return new


def merge(source, target):
    if source.is_dir():
        target.mkdir(exist_ok=True)
        for child in source.iterdir():
            merge(child, target / child.name)
    else:
        os.replace(source, target)


def unpack(path, to=None, overwrite=False, progress=None, password=None, version=None, only=None):
    path = Path(path)
    dest = Path(to) if to else path.resolve().parent
    if isinstance(only, str):
        only = [only]

    with open(path, "rb") as file:
        index = read(file, password)
        chosen = pick_version(index, version)
        files, folders = chosen["files"], chosen["folders"]
        if only:
            files, folders = choose(files, folders, only)

        dest.mkdir(parents=True, exist_ok=True)
        blocks = {index["pieces"][n][1] for f in files for n in f["pieces"]}
        need = sum(index["blocks"][n][3] for n in blocks) + sum(f["size"] for f in files)
        free = shutil.disk_usage(dest).free
        if need > free:
            raise OSError(f"not enough space, needs {need >> 20} MB and you have {free >> 20} MB")

        with tempfile.TemporaryDirectory(dir=dest, prefix=".hna-") as temp:
            store = Path(temp) / "data"
            out = Path(temp) / "out"
            out.mkdir()
            starts = expand(file, index, files, store)
            write_files(store, starts, out, index["pieces"], files, folders, progress)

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


def contents(path, password=None, version=None):
    with open(path, "rb") as file:
        chosen = pick_version(read(file, password), version)
    return [(entry["name"], entry["size"]) for entry in chosen["files"]]
