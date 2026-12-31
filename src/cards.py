"""Raw single-game PS1 memory cards. Never infer a save from file existence."""
from functools import reduce
from operator import xor
from pathlib import Path
import os
import re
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


def _normalize_sjis(text):
    out = []
    for ch in text:
        code = ord(ch)
        if code == 0x3000:
            out.append(' ')
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    return ''.join(out).strip()


def decode_title(block):
    # NUL never occurs inside a Shift-JIS character, so the first one always ends the title.
    raw_title = block[4:68].split(b'\x00', 1)[0].rstrip(b'\xff')
    if not raw_title:
        return ''
    try:
        return _normalize_sjis(raw_title.decode('cp932', errors='ignore'))
    except LookupError:
        return raw_title.decode('ascii', errors='ignore').strip()


def list_slots(raw):
    count(raw)
    slots = []
    for i in range(1, 16):
        frame = raw[i*128:i*128+128]
        used = frame[0] == 0x51
        if used:
            product = frame[10:30].split(b'\x00', 1)[0].decode('ascii', errors='replace')
            title = decode_title(raw[i*8192:(i+1)*8192]) or product
        else:
            product = ''
            title = ''
        slots.append(dict(slot=i, used=used, product=product, title=title))
    return slots


def read(path):
    if path.is_symlink() or path.stat().st_size != SIZE:
        raise ValueError("Select an ordinary 128 KiB memory card file (.mcd, .mcr or .srm).")
    raw = path.read_bytes()
    count(raw)
    return raw


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
        try:
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def save_name(raw, slot):
    return bytes(raw[slot*128+10:slot*128+31]).split(b"\x00", 1)[0]


def _unique_name(raw, name, skip):
    """Return a save name not used elsewhere on the card.

    Games open saves by name, so a second copy under the same name could never be loaded.
    Granstream names its saves BISLUS-00597granA, granB and so on.
    """
    taken = {save_name(raw, i) for i in range(1, 16) if i != skip and raw[i*128] == 0x51}
    if name not in taken or not re.fullmatch(rb".*gran[A-O]", name):
        return name
    return next((c for c in (name[:-1] + bytes([65 + i]) for i in range(15)) if c not in taken), name)


class Card:
    def __init__(self, data, med=False, backend=None, filename=None):
        if backend == 'beetle':
            self.path = data / "beetlecards" / (filename or "Granstream.srm")
            kind = "beetle"
        elif med or backend == 'mednafen':
            self.path = data / "medcards" / "Reforged.0.mcr"
            kind = "mednafen"
        else:
            self.path = data / "memcards" / NAME  # card written by the v0.1/v0.2 DuckStation backend
            kind = ""
        # One history per backend, so sessions on one cannot rotate out or overwrite the other's saves.
        self.shared_backups = data / "backups"
        self.backups = self.shared_backups / kind
        if any(p.resolve() != p for p in (self.path, self.backups)):
            raise ValueError("Card folders must stay inside the private profile.")

    def prepare(self):
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("xb") as file:
                file.write(blank())
        return count(read(self.path))

    def slots(self):
        if not self.path.exists():
            return list_slots(blank())
        return list_slots(read(self.path))

    def export(self, target):
        raw = read(self.path)
        if target.suffix.lower() != ".mcd":
            raise ValueError("Use a new .mcd filename.")
        with target.open("xb") as file:
            file.write(raw)

    def _backup_path(self, suffix=".mcd"):
        self.backups.mkdir(parents=True, exist_ok=True)
        stamp = time.time_ns()
        # The Windows clock can return the same value for several calls in a row.
        while any(self.backups.glob(f"Granstream-{stamp}.*")):
            stamp += 1
        return self.backups / f"Granstream-{stamp}{suffix}"

    def _backup_files(self, folder=None):
        return sorted((folder or self.backups).glob("Granstream-*.mcd"), key=lambda f: f.name, reverse=True)

    def backup(self, limit=0, routine=False):
        """Copy the card to its history. Routine launch backups skip blank and unchanged cards,
        so replaying without saving does not rotate out older progress."""
        if not self.path.exists():
            return
        if routine:
            raw = read(self.path)
            newest = next(iter(self._backup_files()), None)
            if not count(raw) or (newest and newest.read_bytes() == raw):
                return
        self.export(self._backup_path())
        if limit and limit > 0:
            for old in self._backup_files()[limit:]:
                old.unlink(missing_ok=True)

    def preserve(self, limit=0):
        """Back up before replacing the card. A damaged card is kept too, but not as a restorable backup."""
        if not self.path.exists():
            return
        try:
            read(self.path)
        except ValueError:
            self._backup_path(".damaged").write_bytes(self.path.read_bytes())
        else:
            self.backup(limit=limit)

    def list_backups(self):
        # Backups made before histories were split are still offered on every backend.
        paths = self._backup_files()
        if self.backups != self.shared_backups:
            paths += self._backup_files(self.shared_backups)
        items = []
        for path in sorted(paths, key=lambda f: f.name, reverse=True):
            try:
                titles = [s['title'] for s in list_slots(read(path)) if s['used']]
                summary = '   /   '.join(titles[:2])[:78]
                if len(titles) > 2:
                    summary += f'   +{len(titles)-2}'
                items.append(dict(path=path, mtime=path.stat().st_mtime, saves=len(titles), summary=summary,
                                  shared=path.parent != self.backups))
            except (OSError, ValueError):
                continue
        return items

    def restore(self, source, limit=0):
        raw = read(source)
        if not count(raw):
            raise ValueError("No matching save found on this card.")
        self.preserve(limit=limit)
        atomic(self.path, raw)

    def delete_slot(self, slot_num, limit=0):
        if not 1 <= slot_num <= 15:
            raise ValueError("Slot must be between 1 and 15.")
        self.prepare()
        raw = bytearray(read(self.path))
        n = slot_num * 128
        if raw[n] != 0x51:
            raise ValueError(f"Slot {slot_num} is already empty.")
        self.backup(limit=limit)
        raw[n:n+128] = bytes(128)
        raw[n] = 0xa0
        raw[n+8:n+10] = b"\xff\xff"
        raw[n+127] = reduce(xor, raw[n:n+127])
        raw[slot_num*8192:(slot_num+1)*8192] = b"\xff" * 8192
        count(raw)
        atomic(self.path, bytes(raw))

    def copy_slot(self, source_raw, src_slot, dst_slot=None, limit=0, overwrite=False):
        if not 1 <= src_slot <= 15:
            raise ValueError("Source slot must be between 1 and 15.")
        count(source_raw)
        src_n = src_slot * 128
        if source_raw[src_n] != 0x51:
            raise ValueError(f"Source slot {src_slot} is empty.")
        self.prepare()
        raw = bytearray(read(self.path))
        if dst_slot is None:
            for i in range(1, 16):
                if raw[i*128] != 0x51:
                    dst_slot = i
                    break
            if dst_slot is None:
                raise ValueError("Destination card is full (15 of 15 slots in use).")
        if not 1 <= dst_slot <= 15:
            raise ValueError("Destination slot must be between 1 and 15.")
        if raw[dst_slot*128] == 0x51 and not overwrite:
            raise ValueError(f"Slot {dst_slot} already holds a save.")
        self.backup(limit=limit)
        dst_n = dst_slot * 128
        frame = bytearray(source_raw[src_n:src_n+128])
        name = _unique_name(raw, save_name(source_raw, src_slot), dst_slot)
        frame[10:31] = name.ljust(21, b"\x00")
        frame[127] = reduce(xor, frame[:127])
        raw[dst_n:dst_n+128] = frame
        raw[dst_slot*8192:(dst_slot+1)*8192] = source_raw[src_slot*8192:(src_slot+1)*8192]
        count(raw)
        atomic(self.path, bytes(raw))
        return dst_slot
