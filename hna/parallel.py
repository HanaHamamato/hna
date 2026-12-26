import lzma
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from .format import squeezed, stored


def shrinks(piece):
    return len(piece) < 4096 or len(zlib.compress(piece, 1)) < len(piece) * 0.97


class Blocks:
    def __init__(self, out, blocks, size, fast, threads, lock):
        self.out = out
        self.blocks = blocks
        self.size = size
        self.fast = fast
        self.lock = lock
        self.threads = threads
        self.pool = ThreadPoolExecutor(threads)
        self.waiting = deque()
        self.open = {stored: None, squeezed: None}
        self.added = 0

    def add(self, piece):
        method = squeezed if shrinks(piece) else stored
        if self.open[method] is None:
            self.open[method] = (len(self.blocks), bytearray())
            self.blocks.append(None)

        number, data = self.open[method]
        spot = len(data)
        data += piece
        if len(data) >= self.size:
            self.send(method)
        return number, spot

    def send(self, method):
        number, data = self.open[method]
        self.open[method] = None
        self.waiting.append(self.pool.submit(self.squeeze, number, method, data))
        while len(self.waiting) > self.threads:
            self.write()

    def squeeze(self, number, method, data):
        raw = len(data)
        if method == stored:
            packed = bytes(data)
        elif self.fast:
            packed = lzma.compress(data, preset=1)
        else:
            window = max(1 << 16, raw)
            packed = lzma.compress(data, filters=[{"id": lzma.FILTER_LZMA2, "preset": 9, "dict_size": window}])
        if self.lock:
            packed = self.lock.seal(packed, b"block%d" % number)
        return number, method, raw, packed

    def write(self):
        number, method, raw, packed = self.waiting.popleft().result()
        self.blocks[number] = [self.out.tell(), len(packed), method, raw]
        self.out.write(packed)
        self.added += len(packed)

    def finish(self):
        for method in (squeezed, stored):
            if self.open[method]:
                self.send(method)
        while self.waiting:
            self.write()

    def close(self):
        self.pool.shutdown(wait=True)
