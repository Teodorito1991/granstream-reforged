"""Raw single-game PS1 memory cards. Never infer a save from file existence."""
from functools import reduce
from operator import xor
from pathlib import Path
import tempfile
import time

NAME = "Granstream Saga, The (USA)_1.mcd"
SIZE = 128 * 1024


def blank():
    raw = bytearray(SIZE)
    raw[8192:] = b"\xff" * (SIZE - 8192)
    raw[:2] = b"MC"
    for i in range(36):
        n = 128 * i
        if i:
            raw[n+8:n+10] = b"\xff\xff"
            if i < 16:
                raw[n] = 0xa0
            else:
                raw[n:n+4] = b"\xff" * 4
        raw[n+127] = reduce(xor, raw[n:n+127])
    raw[8064:8192] = raw[:128]
    return bytes(raw)


def count(raw):
    if len(raw) != SIZE or raw[:2] != b"MC":
        raise ValueError("Expected a raw 128 KiB PS1 card.")
    saved = 0
    for i in range(16):
        frame = raw[i*128:i*128+128]
        if reduce(xor, frame):
            raise ValueError(f"Bad card checksum in frame {i}.")
        if not i or frame[0] in (0xa0, 0xa1, 0xa2, 0xa3):
            continue
        if (frame[0] != 0x51 or b"SLUS-00597" not in frame[10:30]
                or frame[8:10] != b"\xff\xff" or raw[i*8192:i*8192+2] != b"SC"):
            raise ValueError("Expected only one-block SLUS-00597 saves. Original card preserved.")
        saved += 1
    return saved


def read(path):
    if path.is_symlink() or path.stat().st_size != SIZE:
        raise ValueError("Select an ordinary 128 KiB .mcd file.")
    raw = path.read_bytes()
    count(raw)
    return raw


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(raw)
    Path(tmp.name).replace(path)


class Card:
    def __init__(self, data, med=False):
        self.path = data / "memcards" / NAME
        if med:
            self.path = data / "medcards" / "Reforged.0.mcr"
        self.backups = data / "backups"
        if any(p.resolve() != p for p in (self.path, self.backups)):
            raise ValueError("Card folders must stay inside the private profile.")

    def prepare(self):
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("xb") as file:
                file.write(blank())
        return count(read(self.path))

    def export(self, target):
        raw = read(self.path)
        if target.suffix.lower() != ".mcd":
            raise ValueError("Use a new .mcd filename.")
        with target.open("xb") as file:
            file.write(raw)

    def backup(self):
        if self.path.exists():
            self.backups.mkdir(parents=True, exist_ok=True)
            self.export(self.backups / f"Granstream-{time.time_ns()}.mcd")

    def restore(self, source):
        raw = read(source)
        if not count(raw):
            raise ValueError("No matching save found on this card.")
        self.backup()
        atomic(self.path, raw)
