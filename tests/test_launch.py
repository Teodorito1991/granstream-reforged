import configparser
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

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

    def test_profile(self):
        for scale in range(1, 5):
            for aspect in ("4:3", "16:9", "Auto (Game Native)"):
                c = configparser.ConfigParser(strict=False)
                c.read_string(launch.settings(self.track, scale, aspect))
                self.assertEqual(c["Display"]["AspectRatio"], aspect)
                self.assertEqual(c["GPU"].getint("ResolutionScale"), scale)
                self.assertEqual(c["BIOS"]["SearchDirectory"], str(self.root))
                self.assertEqual(c["Pad1"]["Type"], "DigitalController")

    def test_command(self):
        exe = self.root / "test app.exe"
        exe.write_bytes(b"-dataroot")
        bios = self.root / "bios.bin"
        bios.write_bytes(bytes(524288))
        argv = ["launch", str(self.cue), "--duckstation", str(exe), "--bios", str(bios)]
        with patch.object(launch, "ROOT", self.root), patch.object(launch, "validate"), \
             patch.object(launch, "BIOS", launch.digest(bios)), patch.object(launch.subprocess, "call", return_value=0) as call:
            with patch.object(sys, "argv", argv+["--check"]):
                launch.main()
                call.assert_not_called()
                self.assertFalse((self.root/"local").exists())
            for mode in ("-fullscreen", "-nofullscreen"):
                with patch.object(sys, "argv", argv+(["--fullscreen"] if mode=="-fullscreen" else [])):
                    self.assertEqual(launch.main(), 0)
                    cmd = call.call_args.args[0]
                    self.assertEqual(cmd[-3:], [mode, "--", self.cue])
                    self.assertEqual(cmd[1:3], ["-dataroot", self.root/"local"/"SLUS-00597"])
            exe.write_bytes(b"old")
            with patch.object(sys, "argv", argv), self.assertRaisesRegex(ValueError, "dataroot"):
                launch.main()
    def test_pad(self):
        profile = launch.settings(self.track, 2, "4:3", True)
        self.assertIn("Start = SDL-0/Start", profile)
        self.assertIn("Cross = SDL-0/A", profile)
        self.assertIn("Start = Keyboard/Enter", profile)

    def test_lock(self):
        import msvcrt
        exe = self.root / "test.exe"
        exe.write_bytes(b"-dataroot")
        bios = self.root / "bios.bin"
        bios.write_bytes(bytes(524288))
        data = self.root/"local"/"SLUS-00597"
        data.mkdir(parents=True)
        args = ["launch", str(self.cue), "--duckstation", str(exe), "--bios", str(bios)]
        with patch.object(launch, "ROOT", self.root), patch.object(launch, "validate"), \
             patch.object(launch, "BIOS", launch.digest(bios)), patch.object(sys, "argv", args), \
             (data/"session.lock").open("a+b") as lock:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            with self.assertRaisesRegex(ValueError, "busy"):
                launch.main()
