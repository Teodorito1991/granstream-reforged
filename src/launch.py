"""Disc verification and the session lock shared by every backend."""
import hashlib
import os
from contextlib import contextmanager
if os.name == "nt":
    import msvcrt
else:
    import fcntl
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DISC = "3900651978f15555ac44fecfd42e5d315dee207e18fc635ae814d22da1a7cda1"
BIOS = "71af94d1e47a68c11e8fdb9f8368040601514a42a5a399cda48c7d3bff1e99d3"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(cue):
    if cue.suffix.lower() != ".cue" or cue.stat().st_size > 4096:
        raise ValueError("Select the single-track USA .cue file.")
    match = re.fullmatch(
        r'\s*FILE[ \t]+"([^"\\/:\r\n]+\.bin)"[ \t]+BINARY[ \t]*\n'
        r'[ \t]*TRACK[ \t]+01[ \t]+MODE2/2352[ \t]*\n'
        r'[ \t]*INDEX[ \t]+01[ \t]+00:00:00\s*',
        cue.read_text(encoding="utf-8-sig"), re.I)
    if not match:
        raise ValueError("Unsupported CUE layout or external track path.")
    track = cue.with_name(match[1]).resolve(strict=True)
    if track.parent != cue.parent or track.stat().st_size != 581769552 or digest(track) != DISC:
        raise ValueError("Expected the verified SLUS-00597 USA track.")
    return track


@contextmanager
def locked(data):
    data.mkdir(parents=True, exist_ok=True)
    with (data/"session.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("Profile busy. Close the other launcher first.") from error
        yield
