# hna

my own file format. it packs files into a `.hna` file and makes them small, really small if stuff repeats.

## install

```
pip install git+https://github.com/HanaHamamato/hna
```

## use

```
hna pack photos notes.txt -o stuff.hna
hna list stuff.hna
hna unpack stuff.hna
hna unpack stuff.hna -to folder
```

`unpack` puts things next to the `.hna` file. if something with the same name is already there, you get `photos (2)`. add `--overwrite` to replace it.

if your computer says `hna` is not found, use `python -m hna` instead.

## in python

```python
import hna

hna.pack(["photos", "notes.txt"], "stuff.hna")
hna.unpack("stuff.hna", "folder")
hna.contents("stuff.hna")
```

## how small?

| what | before | zip | hna |
|---|---|---|---|
| 30 almost identical log files (the demo) | 65 MB | 11 MB | 0.24 MB |
| a folder of python code | 49 MB | 14 MB | 7 MB |

photos, videos, music and zips stay about the same size. they are compressed already and nothing can fix that.

## how it works

1. files get cut into pieces
2. a piece that shows up twice is only saved once
3. everything gets squeezed with LZMA
4. every file is checked when you unpack

## good to know

- people need `hna` installed to open your files
- packing big stuff can use about 700 MB of memory. use `--fast` on an old computer
- unpacking needs enough free space for the files and a temporary copy
- shortcuts and symlinks are skipped
- no passwords yet

## try it

```
pip install .
python examples/demo.py
```

## tests

```
python -m unittest discover tests
```

## license

MIT
