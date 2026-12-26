import random
import tempfile
import zipfile
from pathlib import Path

import hna


def mb(size):
    return f"{size / 1024 / 1024:.2f} MB"


random.seed(1)

with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp) / "backups"
    folder.mkdir()

    lines = []
    for i in range(80000):
        lines.append(f"12:{i % 60:02} user{random.randint(1, 500)} opened page {random.randint(1, 50)}\n")
    log = "".join(lines)

    for day in range(1, 31):
        (folder / f"day{day}.log").write_text(log + f"end of day {day}\n")

    print("packing, this takes a moment")
    result = hna.pack(folder, Path(temp) / "backups.hna")

    zipped = Path(temp) / "backups.zip"
    with zipfile.ZipFile(zipped, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in folder.iterdir():
            archive.write(file, file.name)

    print("folder:", mb(result.original))
    print("zip:   ", mb(zipped.stat().st_size))
    print("hna:   ", mb(result.packed))

    project = Path(temp) / "project.hna"
    hna.save(project, folder)
    for day in range(1, 10):
        with open(folder / f"day{day}.log", "a") as file:
            file.write("one more line\n")
        hna.save(project, folder)
    print("10 versions:", mb(project.stat().st_size))
