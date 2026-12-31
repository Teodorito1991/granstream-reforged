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


class IntegratedHD(unittest.TestCase):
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
            hashes[name] = (hashlib.sha256(raw).hexdigest(), hashlib.sha256(b'older ' + raw).hexdigest())
        self.source = beetle.card(self.data, cue).path
        cards.atomic(self.source, fixture('Original'))
        self.profile = m.fresh()['profiles']['Default']
        for mock in (patch.object(m, 'HOME', home), patch.object(beetle, 'EON_PACK', hashes),
                     patch.object(m, 'verify', return_value=(exe, cue, bios, self.data))):
            mock.start()
            self.addCleanup(mock.stop)

    def test_play(self):
        with patch.object(beetle.subprocess, 'call', return_value=0) as call:
            m.run(self.paths, self.profile)
            root = self.data / 'beetle-hd'
            self.assertEqual(call.call_args.args[0][2], root / 'cores' / beetle.CORE_NAME)
            cfg = (root / 'retroarch.cfg').read_text()
            self.assertIn('beetle-hd/states', cfg.replace(chr(92), '/'))
            self.assertIn('beetlecards', cfg)
            self.assertEqual(cards.read(self.source), fixture('Original'))
            self.profile['hd_eon'] = False
            m.run(self.paths, self.profile)
            self.assertEqual(call.call_args.args[0][2], beetle.core_path(self.paths[2]))
            self.assertNotIn('reforged_models', (self.data / 'beetle/retroarch-core-options.cfg').read_text())

    def test_compatibility(self):
        self.assertTrue(m.resolve(m.migrate_profile({}), 'beetle')[0]['hd_eon'])
        self.assertFalse(m.resolve(self.profile, 'mednafen')[0]['hd_eon'])
        for changes in [dict(beetle_driver='gl'), dict(beetle_dump_tex=True),
                        dict(beetle_replace_tex=True), dict(beetle_preset='Original')]:
            self.assertFalse(m.resolve(dict(self.profile, **changes), 'beetle')[0]['hd_eon'])
        self.pack.rename(self.pack.with_name('absent'))
        self.assertFalse(m.resolve(self.profile, 'beetle')[0]['hd_eon'])

    def test_accepted_cores(self):
        core = self.pack / beetle.CORE_NAME
        self.assertIn('exploration and battle', ' '.join(m.resolve(self.profile, 'beetle')[1]))
        core.write_bytes(b'older ' + beetle.CORE_NAME.encode())
        notes = ' '.join(m.resolve(self.profile, 'beetle')[1])
        self.assertIn('active in exploration.', notes)
        with patch.object(beetle.subprocess, 'call', return_value=0) as call:
            m.run(self.paths, self.profile)
        self.assertEqual(call.call_args.args[0][2].read_bytes(), core.read_bytes())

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
                        m.run(self.paths, self.profile)
                path.write_bytes(name.encode())
            call.assert_not_called()
            self.assertEqual(cards.read(self.source), fixture('Original'))
