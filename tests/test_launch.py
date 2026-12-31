from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import launch


class Launcher(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.cue = self.root / "game.cue"
        self.track = self.root / "game.bin"
        self.track.write_bytes(b"short")
        self.cue.write_text('FILE "game.bin" BINARY\n TRACK 01 MODE2/2352\n INDEX 01 00:00:00\n')

    def test_short_file(self):
        with self.assertRaisesRegex(ValueError, "SLUS"):
            launch.validate(self.cue)

    def test_layout(self):
        original = self.cue.read_text()
        for bad in (original.replace("game.bin", "../game.bin"), original*2,
                    original.replace("2352", "2048"), original.replace("00:00:00", "00:02:00")):
            self.cue.write_text(bad)
            with self.assertRaisesRegex(ValueError, "layout"):
                launch.validate(self.cue)

    def test_missing(self):
        self.track.unlink()
        with self.assertRaises(FileNotFoundError):
            launch.validate(self.cue)

    def test_digest(self):
        self.assertEqual(len(launch.digest(self.track)), 64)

    def test_lock(self):
        data = self.root / "runtime"
        with launch.locked(data):
            with self.assertRaisesRegex(ValueError, "busy"):
                with launch.locked(data):
                    self.fail("A second session must not start")
        with launch.locked(data):
            pass  # released again


if __name__ == "__main__":
    unittest.main()
