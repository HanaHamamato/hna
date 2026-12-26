import hashlib
import os
import time
from collections import namedtuple
from pathlib import Path

from .chunks import split
from .format import header, magic, read, read_block, write_index
from .parallel import Blocks
from .password import Lock

Result = namedtuple("Result", "path original packed version added")

normal_block = 64 << 20
turbo_block = 16 << 20


def find_files(sources, skip):
    files = []
    folders = []
    used = set()

    for source in map(Path, sources):
        if not source.exists():
            raise FileNotFoundError(f"can't find {source}")
        name = source.resolve().name
        if not name:
            raise ValueError("pick a folder or file, not a whole drive")
        if name in used:
            raise ValueError(f"two things are both called {name}")
        used.add(name)

        if source.is_file():
            files.append((source, name))
            continue

        folders.append(name)
        for root, dirs, names in os.walk(source):
            dirs.sort()
            inside = Path(name) / Path(root).relative_to(source)
            folders += [(inside / d).as_posix() for d in dirs if not (Path(root) / d).is_symlink()]
            for item in names:
                path = Path(root) / item
                if path.is_symlink() or not path.is_file() or path.resolve() in skip:
                    continue
                files.append((path, (inside / item).as_posix()))

    files.sort(key=lambda f: (f[0].suffix.lower(), f[0].name.lower(), f[1]))
    return files, folders


def fingerprint(piece):
    return hashlib.blake2b(piece, digest_size=16).hexdigest()


def copy_old(source, out, old):
    for number, block in enumerate(old["blocks"]):
        offset, packed = block[0], block[1]
        if old["old"]:
            data = read_block(source, old, number)
            for piece in old["pieces"]:
                if piece[1] == number:
                    piece[0] = fingerprint(data[piece[2]:piece[2] + piece[3]])
        source.seek(offset)
        block[0] = out.tell()
        while packed:
            chunk = source.read(min(packed, 1 << 20))
            out.write(chunk)
            packed -= len(chunk)


def write(output, sources, old, source, password, fast, turbo, progress):
    part = output.with_name(output.name + ".part")
    files, folders = find_files(sources, {output.resolve(), part.resolve()})
    total = sum(path.stat().st_size for path, _ in files)

    if old:
        lock, salt = old["lock"], old["salt"]
        previous = {f["name"]: f for f in old["versions"][-1]["files"]}
    else:
        salt = os.urandom(16) if password else bytes(16)
        lock = Lock(password, salt) if password else None
        previous = {}

    blocks = old["blocks"] if old else []
    pieces = old["pieces"] if old else []
    entries = []
    done = 0

    try:
        with open(part, "wb") as out:
            out.write(header.pack(magic, 1 if lock else 0, salt))
            if old:
                copy_old(source, out, old)
            known = {piece[0]: number for number, piece in enumerate(pieces)}
            size = turbo_block if turbo else normal_block
            threads = min(4, os.cpu_count() or 1) if turbo else 1
            writer = Blocks(out, blocks, size, fast, threads, lock)

            try:
                for path, name in files:
                    info = path.stat()
                    before = previous.get(name)
                    if before and before["size"] == info.st_size and before["time"] == info.st_mtime_ns:
                        entries.append(before)
                        done += before["size"]
                        continue

                    check = hashlib.blake2b(digest_size=20)
                    used = []
                    length = 0
                    with open(path, "rb") as file:
                        for piece in split(file):
                            check.update(piece)
                            key = fingerprint(piece)
                            if key not in known:
                                known[key] = len(pieces)
                                pieces.append([key, *writer.add(piece), len(piece)])
                            used.append(known[key])
                            length += len(piece)
                            done += len(piece)
                            if progress:
                                progress(done, total)
                    entries.append({"name": name, "size": length, "time": info.st_mtime_ns,
                                    "check": check.hexdigest(), "pieces": used})
                writer.finish()
            finally:
                writer.close()

            versions = old["versions"] if old else []
            versions.append({"made": int(time.time()), "added": writer.added,
                             "files": entries, "folders": folders})
            write_index(out, {"blocks": blocks, "pieces": pieces, "versions": versions}, lock)

        if source:
            source.close()
        os.replace(part, output)
    finally:
        if part.exists():
            part.unlink()

    original = sum(entry["size"] for entry in entries)
    return Result(output, original, output.stat().st_size, len(versions), writer.added)


def listed(sources):
    if isinstance(sources, (str, os.PathLike)):
        sources = [sources]
    if not sources:
        raise ValueError("nothing to pack")
    return sources


def pack(sources, output=None, fast=False, overwrite=False, progress=None,
         password=None, turbo=False):
    sources = listed(sources)
    output = Path(output or Path(sources[0]).resolve().name + ".hna")
    if output.exists() and not overwrite:
        raise FileExistsError(f"{output} already exists")
    return write(output, sources, None, None, password, fast, turbo, progress)


def save(archive, sources, password=None, fast=False, progress=None, turbo=False):
    archive = Path(archive)
    sources = listed(sources)
    if not archive.exists():
        return write(archive, sources, None, None, password, fast, turbo, progress)

    with open(archive, "rb") as source:
        old = read(source, password)
        if password and not old["lock"]:
            raise ValueError("this file has no password, pack a new one to add it")
        return write(archive, sources, old, source, password, fast, turbo, progress)
