import unittest
from pathlib import Path
import tempfile
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from cards import Card, count, blank, read, reduce, xor


def fixture():
    b = bytearray(blank())
    b[128] = 0x51
    b[133] = 0x20
    b[138:150] = b"BASLUS-00597"
    b[255] = reduce(xor, b[128:255])
    b[8192:8194] = b"SC"
    return b


class Cards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.card = Card(self.root)

    def test_create_reopen(self):
        self.assertEqual(self.card.prepare(), 0)
        self.card.path.write_bytes(fixture())
        self.assertEqual(Card(self.root).prepare(), 1)

    def test_protect(self):
        self.card.prepare()
        file = self.root / "backup.mcd"
        self.card.export(file)
        with self.assertRaises(FileExistsError):
            self.card.export(file)
        for raw in [blank(), b"broken", fixture()[:250], fixture().replace(b"SLUS", b"SLES")]:
            file.write_bytes(raw)
            with self.assertRaises(ValueError):
                self.card.restore(file)
            self.assertEqual(read(self.card.path), blank())

    def test_restore(self):
        self.card.prepare()
        file = self.root / "import.mcd"
        file.write_bytes(fixture())
        self.card.restore(file)
        self.assertEqual(count(read(self.card.path)), 1)
        self.assertEqual(read(next(self.card.backups.iterdir())), blank())
