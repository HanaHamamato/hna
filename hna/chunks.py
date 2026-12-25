import zlib

smallest = 8 * 1024
biggest = 256 * 1024
mask = 255


def cut(data, start, end):
    spot = start + smallest
    while spot < end:
        spot = data.find(b"\n", spot, end)
        if spot == -1:
            break
        spot += 1
        if zlib.crc32(data[spot - 48:spot]) & mask == 0:
            return spot
    return end


def split(stream):
    data = b""
    start = 0
    done = False
    while True:
        if not done and len(data) - start < biggest:
            more = stream.read(1 << 20)
            data = data[start:] + more
            start = 0
            done = not more
            continue
        if start >= len(data):
            return
        end = cut(data, start, min(start + biggest, len(data)))
        yield data[start:end]
        start = end
