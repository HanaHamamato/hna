# hna

my own file format. it packs files into a `.hna` file and makes them small, really small if stuff repeats.

## new in 0.2

- save lots of versions in one file and get any of them back
- take out just one file
- passwords
- right click and double click on windows
- `--turbo` uses more cores
- an `.exe` for people without python

files made with 0.1 still open.

## install

```
pip install git+https://github.com/HanaHamamato/hna
```
Or
```
pip install hna
```

## use

```
hna pack photos notes.txt -o stuff.hna
hna list stuff.hna
hna unpack stuff.hna
hna unpack stuff.hna -to folder
```

if your computer says `hna` is not found, use `python -m hna` instead.

## versions

```
hna save project.hna project
hna history project.hna
hna unpack project.hna --version 2
```

run `save` again after you change things. only the new stuff gets added.

## just one file

```
hna unpack stuff.hna cat.jpg
hna unpack stuff.hna "*.txt"
```

## passwords

```
hna pack diary -o diary.hna --password
```

this hides the files and their names. if you forget the password the files are gone, nobody can get them back.

## windows

```
hna windows install
```

now you can right click a folder to compress it, and double click a `.hna` to open it. `hna windows remove` undoes it.

friends without python can get `hna-setup.exe` from the releases page and run it.

## in python

```python
import hna

hna.pack(["photos", "notes.txt"], "stuff.hna", password="tomato")
hna.unpack("stuff.hna", "folder", password="tomato", only="cat.jpg")

hna.save("project.hna", "project")
hna.history("project.hna")
```

## how small?

| what | before | zip | hna |
|---|---|---|---|
| 30 almost identical log files (the demo) | 65 MB | 11 MB | 0.24 MB |
| a folder of python code | 49 MB | 14 MB | 7 MB |

saving 10 versions of those logs took 0.25 MB.

photos, videos, music and zips stay about the same size. they are compressed already and nothing can fix that.

## good to know

- big folders take a while. `--fast` is much quicker, `--turbo` uses more cores. both make bigger files
- packing big stuff can use about 900 MB of memory, `--fast` needs a lot less
- people need `hna` or the `.exe` to open your files
- hna 0.1 can't open files made with 0.2
- `save` skips files whose size and date didn't change
- `save` needs free space for a fresh copy of the `.hna` file
- shortcuts and symlinks are skipped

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
