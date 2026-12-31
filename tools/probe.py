"""Read only ISO directory records and the boot header of the validated track."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from launch import validate


def inspect(stream):
    def sector(lba):
        stream.seek(2352*lba + 24)
        return stream.read(2048)

    def extent(record):
        return struct.unpack_from("<I", record, 2)[0], struct.unpack_from("<I", record, 10)[0]

    volume = sector(16)
    if volume[1:6] != b"CD001":
        raise ValueError("Missing ISO volume")
    start, size = extent(volume[156:])
    entries = {}
    for i in range((size+2047)//2048):
        data = sector(start+i)
        j = 0
        while j < len(data) and data[j]:
            record = data[j:j+data[j]]
            name = record[33:33+record[32]].decode("ascii").split(";")[0]
            if name not in ("\0", "\1"):
                entries[name] = extent(record)
            j += len(record)
    print("Root:", ", ".join(sorted(entries)))
    boot = sector(entries["SYSTEM.CNF"][0]).splitlines()[0].decode("ascii")
    print(boot)
    lba, length = entries[boot.split("\\")[-1].split(";")[0]]
    header = sector(lba)
    if header[:8] != b"PS-X EXE":
        raise ValueError("Unexpected boot format")
    pc, gp, base, size = struct.unpack_from("<4I", header, 16)
    print(f"EXE bytes {length}, PC {pc:#x}, GP {gp:#x}, load {base:#x}, payload {size:#x}")


if __name__ == "__main__":
    with validate(Path(sys.argv[1]).resolve()).open("rb") as track:
        inspect(track)
