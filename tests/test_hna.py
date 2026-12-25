import contextlib
import hashlib
import io
import json
import lzma
import random
import tempfile
import unittest
from pathlib import Path

import hna
from hna.cli import main
from hna.pack import magic, tail


def noise(size, seed=1):
    return random.Random(seed).randbytes(size)


def files_in(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


def fake(path, name):
    check = hashlib.blake2b(b"hi", digest_size=20).hexdigest()
    entry = {"name": name, "size": 2, "time": 0, "check": check, "pieces": [0]}
    index = lzma.compress(json.dumps({"sizes": [2], "files": [entry], "folders": []}).encode())
    path.write_bytes(magic + lzma.compress(b"hi") + index + tail.pack(len(index), magic))


class HnaTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.archive = self.root / "test.hna"

    def make(self, files, name="stuff"):
        folder = self.root / name
        for path, data in files.items():
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return folder

    def test_round_trip(self):
        files = {"a.txt": b"hello\n" * 5000, "deep/er/b.bin": noise(500000), "empty": b"", "caf\u00e9.txt": b"x"}
        folder = self.make(files)
        (folder / "nothing").mkdir()
        hna.pack(folder, self.archive)
        hna.unpack(self.archive, self.root / "out")
        self.assertEqual(files_in(folder), files_in(self.root / "out" / "stuff"))

    def test_copies_are_stored_once(self):
        data = noise(1000000)
        folder = self.make({"one.bin": data, "two.bin": data})
        result = hna.pack(folder, self.archive)
        self.assertLess(result.packed, 1100000)

    def test_shifted_copy_still_matches(self):
        data = noise(2000000)
        folder = self.make({"one.bin": data, "two.bin": b"new start\n" + data})
        result = hna.pack(folder, self.archive)
        self.assertLess(result.packed, 2500000)

    def test_does_not_overwrite(self):
        folder = self.make({"a.txt": b"old"})
        hna.pack(folder, self.archive)
        (folder / "a.txt").write_bytes(b"new")
        made = hna.unpack(self.archive)
        self.assertEqual(made[0].name, "stuff (2)")
        self.assertEqual((folder / "a.txt").read_bytes(), b"new")

    def test_overwrite(self):
        folder = self.make({"a.txt": b"old"})
        hna.pack(folder, self.archive)
        (folder / "a.txt").write_bytes(b"new")
        hna.unpack(self.archive, overwrite=True)
        self.assertEqual((folder / "a.txt").read_bytes(), b"old")

    def test_damaged_file(self):
        hna.pack(self.make({"a.bin": noise(100000)}), self.archive)
        data = bytearray(self.archive.read_bytes())
        data[len(data) // 2] ^= 1
        self.archive.write_bytes(data)
        with self.assertRaises(hna.BadFile):
            hna.unpack(self.archive, self.root / "out")
        self.assertEqual(list((self.root / "out").iterdir()), [])

    def test_not_a_hna_file(self):
        self.archive.write_bytes(b"just some text in here")
        with self.assertRaises(hna.BadFile):
            hna.contents(self.archive)

    def test_bad_names_are_blocked(self):
        for name in ["../evil.txt", "/evil.txt", "a/../../evil.txt"]:
            fake(self.archive, name)
            with self.assertRaises(hna.BadFile):
                hna.unpack(self.archive, self.root / "out")
        self.assertFalse((self.root / "evil.txt").exists())

    def test_commands(self):
        folder = self.make({"a.txt": b"hi\n" * 100})
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen):
            self.assertEqual(main(["pack", str(folder), "-o", str(self.archive)]), 0)
            self.assertEqual(main(["list", str(self.archive)]), 0)
            self.assertEqual(main(["unpack", str(self.archive), "-to", str(self.root / "out")]), 0)
        self.assertIn("stuff/a.txt", screen.getvalue())


if __name__ == "__main__":
    unittest.main()
