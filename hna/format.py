import json
import lzma
import os
import struct

from .password import Lock

old_magic = b"HNA1"
magic = b"HNA2"
header = struct.Struct(">4sB16s")
tail = struct.Struct(">Q4s")

stored = 0
squeezed = 1


class BadFile(Exception):
    pass


class WrongPassword(BadFile):
    pass


def split_name(name):
    parts = name.split("/")
    for part in parts:
        bad = part in ("", ".", "..") or "\0" in part
        if os.name == "nt":
            bad = bad or ":" in part or "\\" in part or part.endswith((".", " "))
        if bad:
            raise BadFile(f"unsafe file name inside: {name!r}")
    return parts


def is_locked(path):
    with open(path, "rb") as file:
        start = file.read(5)
    return start[:4] == magic and start[4:] == b"\x01"


def unpack_json(raw):
    reader = lzma.LZMADecompressor()
    text = reader.decompress(raw, max_length=1 << 29)
    if not reader.eof:
        raise BadFile("this file is damaged")
    return json.loads(text)


def from_old(index, data_length):
    pieces = []
    spot = 0
    for size in index["sizes"]:
        pieces.append([None, 0, spot, size])
        spot += size
    files = [{**f, "time": int(f["time"] * 1e9)} for f in index["files"]]
    version = {"made": None, "added": data_length, "files": files, "folders": index["folders"]}
    blocks = [[len(old_magic), data_length, squeezed, spot]]
    return {"blocks": blocks, "pieces": pieces, "versions": [version]}


def check(index, start, end):
    blocks = index["blocks"]
    pieces = index["pieces"]
    for offset, packed, method, raw in blocks:
        if offset < start or packed < 0 or offset + packed > end or method not in (stored, squeezed) or raw < 0:
            raise BadFile("this file is damaged")
    for _, block, spot, size in pieces:
        if not 0 <= block < len(blocks) or spot < 0 or size < 0 or spot + size > blocks[block][3]:
            raise BadFile("this file is damaged")
    if not index["versions"]:
        raise BadFile("this file is damaged")
    for version in index["versions"]:
        for entry in version["files"]:
            if any(not 0 <= n < len(pieces) for n in entry["pieces"]):
                raise BadFile("this file is damaged")
            if sum(pieces[n][3] for n in entry["pieces"]) != entry["size"]:
                raise BadFile("this file is damaged")
            split_name(entry["name"])
        for folder in version["folders"]:
            split_name(folder)


def read(file, password=None):
    size = os.fstat(file.fileno()).st_size
    file.seek(0)
    start = file.read(header.size)
    kind = start[:4]
    if kind not in (old_magic, magic) or size < tail.size + 4:
        raise BadFile("this isn't a .hna file")

    file.seek(size - tail.size)
    length, end = tail.unpack(file.read(tail.size))
    first = len(old_magic) if kind == old_magic else header.size
    last = size - tail.size - length
    if end != kind or last < first:
        raise BadFile("this file is damaged or cut off")

    lock = None
    file.seek(last)
    raw = file.read(length)
    if kind == magic and start[4] & 1:
        if not password:
            raise WrongPassword("this file has a password")
        lock = Lock(password, start[5:])
        try:
            raw = lock.open(raw, b"index")
        except Exception:
            raise WrongPassword("wrong password") from None

    try:
        index = unpack_json(raw)
        if kind == old_magic:
            index = from_old(index, last - first)
        check(index, first, last)
    except (lzma.LZMAError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        raise BadFile("this file is damaged") from None

    index["lock"] = lock
    index["salt"] = start[5:] if lock else bytes(16)
    index["old"] = kind == old_magic
    return index


def read_block(file, index, number):
    offset, packed, method, raw = index["blocks"][number]
    file.seek(offset)
    data = file.read(packed)
    try:
        if index["lock"]:
            data = index["lock"].open(data, b"block%d" % number)
        if method == squeezed:
            reader = lzma.LZMADecompressor()
            data = reader.decompress(data, max_length=raw + 1)
    except Exception:
        raise BadFile("this file is damaged") from None
    if len(data) != raw:
        raise BadFile("this file is damaged")
    return data


def write_index(out, index, lock):
    raw = lzma.compress(json.dumps(index, separators=(",", ":")).encode())
    if lock:
        raw = lock.seal(raw, b"index")
    out.write(raw)
    out.write(tail.pack(len(raw), magic))
