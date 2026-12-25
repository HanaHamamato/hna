import hashlib
import json
import lzma
import os
import struct
from collections import namedtuple
from pathlib import Path

from .chunks import split

magic = b"HNA1"
tail = struct.Struct(">Q4s")

Result = namedtuple("Result", "path original packed")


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


def make_compressor(total, fast):
    if fast:
        return lzma.LZMACompressor(preset=1)
    window = max(1 << 20, min(total, 1 << 26))
    filters = [{"id": lzma.FILTER_LZMA2, "preset": 9, "dict_size": window}]
    return lzma.LZMACompressor(filters=filters)


def pack(sources, output=None, fast=False, overwrite=False, progress=None):
    if isinstance(sources, (str, os.PathLike)):
        sources = [sources]
    if not sources:
        raise ValueError("nothing to pack")

    output = Path(output or Path(sources[0]).resolve().name + ".hna")
    if output.exists() and not overwrite:
        raise FileExistsError(f"{output} already exists")
    part = output.with_name(output.name + ".part")

    files, folders = find_files(sources, {output.resolve(), part.resolve()})
    total = sum(path.stat().st_size for path, _ in files)
    compressor = make_compressor(total, fast)
    known = {}
    sizes = []
    entries = []
    done = 0

    try:
        with open(part, "wb") as out:
            out.write(magic)

            for path, name in files:
                check = hashlib.blake2b(digest_size=20)
                pieces = []
                size = 0
                with open(path, "rb") as source:
                    for piece in split(source):
                        check.update(piece)
                        key = hashlib.blake2b(piece, digest_size=20).digest()
                        if key not in known:
                            known[key] = len(sizes)
                            sizes.append(len(piece))
                            out.write(compressor.compress(piece))
                        pieces.append(known[key])
                        size += len(piece)
                        done += len(piece)
                        if progress:
                            progress(done, total)
                entries.append({"name": name, "size": size, "time": path.stat().st_mtime,
                                "check": check.hexdigest(), "pieces": pieces})

            out.write(compressor.flush())
            index = {"sizes": sizes, "files": entries, "folders": folders}
            packed_index = lzma.compress(json.dumps(index).encode())
            out.write(packed_index)
            out.write(tail.pack(len(packed_index), magic))

        os.replace(part, output)
    finally:
        if part.exists():
            part.unlink()

    return Result(output, done, output.stat().st_size)
