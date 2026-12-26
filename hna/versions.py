from collections import namedtuple

from .format import read

Version = namedtuple("Version", "number made files size added")


def pick_version(index, number=None):
    versions = index["versions"]
    if number is None:
        return versions[-1]
    if not 1 <= number <= len(versions):
        raise ValueError(f"there's no version {number}, this file has {len(versions)}")
    return versions[number - 1]


def history(path, password=None):
    with open(path, "rb") as file:
        versions = read(file, password)["versions"]
    return [Version(number, v["made"], len(v["files"]), sum(f["size"] for f in v["files"]), v["added"])
            for number, v in enumerate(versions, 1)]
