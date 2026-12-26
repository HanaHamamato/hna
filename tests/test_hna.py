import contextlib
import hashlib
import io
import json
import lzma
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import hna
from hna import windows
from hna.cli import main
from hna.format import old_magic, read, stored, tail

old_file = Path(__file__).with_name("from_0_1.hna")


def noise(size, seed=1):
    return random.Random(seed).randbytes(size)


def files_in(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


def fake(path, name):
    check = hashlib.blake2b(b"hi", digest_size=20).hexdigest()
    entry = {"name": name, "size": 2, "time": 0, "check": check, "pieces": [0]}
    index = lzma.compress(json.dumps({"sizes": [2], "files": [entry], "folders": []}).encode())
    path.write_bytes(old_magic + lzma.compress(b"hi") + index + tail.pack(len(index), old_magic))


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.archive = self.root / "test.hna"
        self.out = self.root / "out"

    def make(self, files, name="stuff"):
        folder = self.root / name
        for path, data in files.items():
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return folder


class PackTest(Base):
    def test_round_trip(self):
        files = {"a.txt": b"hello\n" * 5000, "deep/er/b.bin": noise(500000), "empty": b"", "caf\u00e9.txt": b"x"}
        folder = self.make(files)
        (folder / "nothing").mkdir()
        hna.pack(folder, self.archive)
        hna.unpack(self.archive, self.out)
        self.assertEqual(files_in(folder), files_in(self.out / "stuff"))

    def test_turbo(self):
        folder = self.make({f"{n}.txt": f"line {n}\n".encode() * 200000 for n in range(12)})
        hna.pack(folder, self.archive, turbo=True)
        hna.unpack(self.archive, self.out)
        self.assertEqual(files_in(folder), files_in(self.out / "stuff"))

    def test_copies_are_stored_once(self):
        data = noise(1000000)
        result = hna.pack(self.make({"one.bin": data, "two.bin": data}), self.archive)
        self.assertLess(result.packed, 1100000)

    def test_shifted_copy_still_matches(self):
        data = noise(2000000)
        result = hna.pack(self.make({"one.bin": data, "two.bin": b"new start\n" + data}), self.archive)
        self.assertLess(result.packed, 2500000)

    def test_random_data_is_not_squeezed(self):
        hna.pack(self.make({"photo.jpg": noise(500000)}), self.archive)
        with open(self.archive, "rb") as file:
            blocks = read(file)["blocks"]
        self.assertEqual([block[2] for block in blocks], [stored])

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
        with self.assertRaises((hna.BadFile, ValueError)):
            hna.unpack(self.archive, self.out)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_not_a_hna_file(self):
        self.archive.write_bytes(b"just some text in here, long enough to check")
        with self.assertRaises(hna.BadFile):
            hna.contents(self.archive)

    def test_bad_names_are_blocked(self):
        for name in ["../evil.txt", "/evil.txt", "a/../../evil.txt"]:
            fake(self.archive, name)
            with self.assertRaises(hna.BadFile):
                hna.unpack(self.archive, self.out)
        self.assertFalse((self.root / "evil.txt").exists())


class VersionTest(Base):
    def test_old_versions_come_back(self):
        folder = self.make({"a.txt": b"first", "big.bin": noise(500000)})
        hna.save(self.archive, folder)
        (folder / "a.txt").write_bytes(b"second!")
        second = hna.save(self.archive, folder)
        self.assertEqual(second.version, 2)
        self.assertLess(second.added, 1000)

        hna.unpack(self.archive, self.out, version=1)
        self.assertEqual((self.out / "stuff" / "a.txt").read_bytes(), b"first")
        hna.unpack(self.archive, self.root / "new")
        self.assertEqual((self.root / "new" / "stuff" / "a.txt").read_bytes(), b"second!")
        self.assertEqual([v.number for v in hna.history(self.archive)], [1, 2])

    def test_missing_version(self):
        hna.save(self.archive, self.make({"a.txt": b"x"}))
        with self.assertRaises(ValueError):
            hna.unpack(self.archive, self.out, version=5)

    def test_opens_0_1_files(self):
        hna.unpack(old_file, self.out)
        self.assertEqual((self.out / "old" / "hello.txt").read_bytes(), b"from the first version\n")
        self.assertTrue((self.out / "old" / "empty").is_dir())

    def test_save_onto_0_1_file(self):
        self.archive.write_bytes(old_file.read_bytes())
        hna.save(self.archive, self.make({"b.txt": b"added later"}, "more"))
        hna.unpack(self.archive, self.out, version=1)
        hna.unpack(self.archive, self.out, version=2)
        self.assertTrue((self.out / "old" / "deep" / "nums.txt").exists())
        self.assertEqual((self.out / "more" / "b.txt").read_bytes(), b"added later")


class OnlyTest(Base):
    def setUp(self):
        super().setUp()
        folder = self.make({"cat.jpg": b"meow", "src/a.py": b"a", "src/b.py": b"b", "old/cat.jpg": b"older"})
        hna.pack(folder, self.archive)

    def test_one_file(self):
        hna.unpack(self.archive, self.out, only="stuff/cat.jpg")
        self.assertEqual(files_in(self.out), {"cat.jpg": b"meow"})

    def test_folder(self):
        hna.unpack(self.archive, self.out, only=["src"])
        self.assertEqual(files_in(self.out), {"src": None, "src/a.py": b"a", "src/b.py": b"b"})

    def test_same_name_twice(self):
        hna.unpack(self.archive, self.out, only=["cat.jpg"])
        self.assertEqual(sorted(files_in(self.out)), ["cat (2).jpg", "cat.jpg"])

    def test_pattern(self):
        hna.unpack(self.archive, self.out, only=["*.py"])
        self.assertEqual(sorted(files_in(self.out)), ["a.py", "b.py"])

    def test_missing(self):
        with self.assertRaises(ValueError):
            hna.unpack(self.archive, self.out, only=["dog.jpg"])


class PasswordTest(Base):
    def test_locked_file(self):
        folder = self.make({"secret_plans.txt": b"the plan " * 100})
        hna.pack(folder, self.archive, password="tomato")
        self.assertTrue(hna.is_locked(self.archive))
        self.assertNotIn(b"secret_plans", self.archive.read_bytes())

        with self.assertRaises(hna.WrongPassword):
            hna.contents(self.archive)
        with self.assertRaises(hna.WrongPassword):
            hna.unpack(self.archive, self.out, password="potato")

        hna.unpack(self.archive, self.out, password="tomato")
        self.assertEqual(files_in(folder), files_in(self.out / "stuff"))

    def test_save_keeps_it_locked(self):
        folder = self.make({"a.txt": b"one"})
        hna.pack(folder, self.archive, password="tomato")
        (folder / "a.txt").write_bytes(b"two!")
        hna.save(self.archive, folder, password="tomato")
        self.assertTrue(hna.is_locked(self.archive))
        self.assertEqual(len(hna.history(self.archive, "tomato")), 2)
        with self.assertRaises(hna.WrongPassword):
            hna.save(self.archive, folder, password="potato")


class CrashTest(Base):
    def test_failed_save_keeps_the_old_file(self):
        folder = self.make({"a.txt": b"one"})
        hna.save(self.archive, folder)
        before = self.archive.read_bytes()
        (folder / "a.txt").write_bytes(b"two!")

        def stop(done, total):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            hna.save(self.archive, folder, progress=stop)
        self.assertEqual(self.archive.read_bytes(), before)
        self.assertEqual(list(self.root.glob("*.part")), [])


class CommandTest(Base):
    def run_it(self, *args):
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen), contextlib.redirect_stderr(screen):
            code = main([str(a) for a in args])
        return code, screen.getvalue()

    def test_commands(self):
        folder = self.make({"a.txt": b"hi\n" * 100})
        self.assertEqual(self.run_it("pack", folder, "-o", self.archive)[0], 0)
        self.assertEqual(self.run_it("save", self.archive, folder)[0], 0)
        self.assertIn("stuff/a.txt", self.run_it("list", self.archive)[1])
        self.assertIn("2 ", self.run_it("history", self.archive)[1])
        self.assertEqual(self.run_it("unpack", self.archive, "-to", self.out, "--version", "1")[0], 0)
        self.assertEqual(self.run_it("unpack", self.root / "nope.hna")[0], 1)

    def test_password_prompt(self):
        folder = self.make({"a.txt": b"hi"})
        with mock.patch("getpass.getpass", return_value="tomato"):
            self.assertEqual(self.run_it("pack", folder, "-o", self.archive, "--password")[0], 0)
            self.assertIn("stuff/a.txt", self.run_it("list", self.archive)[1])
        with mock.patch("getpass.getpass", return_value="potato"):
            code, text = self.run_it("list", self.archive)
        self.assertEqual(code, 1)
        self.assertIn("wrong password", text)


class FakeKey:
    def __init__(self, store, path):
        self.store, self.path = store, path

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class FakeRegistry:
    HKEY_CURRENT_USER = 1
    REG_SZ = 1

    def __init__(self):
        self.keys = {}

    def CreateKey(self, root, path):
        self.keys.setdefault(path, {})
        return FakeKey(self.keys, path)

    def SetValueEx(self, key, name, zero, kind, value):
        key.store[key.path][name] = value

    def DeleteKey(self, root, path):
        if path not in self.keys:
            raise FileNotFoundError
        del self.keys[path]


class WindowsTest(unittest.TestCase):
    def test_install_and_remove(self):
        registry = FakeRegistry()
        with mock.patch.dict(sys.modules, {"winreg": registry}), mock.patch.object(windows, "refresh"):
            windows.install()
            command = registry.keys[r"Software\Classes\hna.file\shell\open\command"][""]
            self.assertIn('-m hna open "%1"', command)
            self.assertIn(r"Software\Classes\Directory\shell\hna", registry.keys)
            windows.remove()
        self.assertEqual(registry.keys, {})


if __name__ == "__main__":
    unittest.main()
