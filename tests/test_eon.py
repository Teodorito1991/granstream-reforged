import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import beetle
import cards
import profiles as m
from test_cards import fixture


class Preview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.data = home / 'data'
        self.pack = home / 'eon'
        self.pack.mkdir()
        self.paths = [home / x for x in ('test.cue', 'bios.bin', 'retroarch.exe')]
        cue, bios, exe = self.paths
        bios.write_bytes(b'test bios')
        hashes = {}
        for name in beetle.EON_PACK:
            raw = name.encode()
            (self.pack / name).write_bytes(raw)
            hashes[name] = hashlib.sha256(raw).hexdigest()
        self.source = beetle.card(self.data, cue).path
        self.preview = beetle.card(self.data / 'eon-preview', cue).path
        cards.atomic(self.source, fixture('Original'))
        self.profile = m.fresh()['profiles']['Default']
        for mock in (patch.object(m, 'HOME', home), patch.object(beetle, 'EON_PACK', hashes),
                     patch.object(m, 'verify', return_value=(exe, cue, bios, self.data))):
            mock.start()
            self.addCleanup(mock.stop)

    def test_isolation(self):
        self.profile.update(beetle_driver='gl', beetle_ssaa=True)
        with patch.object(beetle.subprocess, 'call', return_value=0) as call:
            m.preview_eon(self.paths, self.profile)
            root = self.data / 'eon-preview' / 'beetle'
            self.assertEqual(call.call_args.args[0][2], root / 'cores' / beetle.CORE_NAME)
            self.assertIn('video_driver = "vulkan"', (root / 'retroarch.cfg').read_text())
            self.assertEqual(self.profile['beetle_driver'], 'gl')
            self.assertEqual(cards.read(self.preview), cards.read(self.source))
            cards.atomic(self.preview, fixture('Preview'))
            m.preview_eon(self.paths, self.profile)
            self.assertEqual(cards.read(self.preview), fixture('Preview'))
            self.assertEqual(cards.read(self.source), fixture('Original'))
            m.run(self.paths, self.profile)
            self.assertEqual(call.call_args.args[0][2], beetle.core_path(self.paths[2]))
            self.assertNotIn('reforged_models', (self.data / 'beetle/retroarch-core-options.cfg').read_text())

    def test_invalid_inputs(self):
        with patch.object(beetle.subprocess, 'call') as call:
            for name in beetle.EON_PACK:
                path = self.pack / name
                for raw in (None, b'changed'):
                    if raw is None:
                        path.unlink()
                    else:
                        path.write_bytes(raw)
                    with self.assertRaises(ValueError):
                        m.preview_eon(self.paths, self.profile)
                path.write_bytes(name.encode())
            with self.assertRaises(ValueError):
                m.preview_eon(['', '', 'mednafen.exe'], self.profile)
            call.assert_not_called()
            self.assertFalse(self.preview.exists())
