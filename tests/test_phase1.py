"""Regression tests for Phase 1: Mednafen graphics, keybinds, difficulty/cheats, and card QoL."""
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import app
import cards
import difficulty as diff
import mednafen as med
import profiles as m
from test_cards import fixture


class MednafenGraphicsAndKeys(unittest.TestCase):
    def test_med_presets_and_arguments(self):
        p = m.fresh()['profiles']['Default']
        for name, expected in med.MED_PRESETS.items():
            m.med_preset(p, name)
            m.check(p)
            argv = med.arguments(Path('mednafen.exe'), Path('game.cue'), Path('bios.bin'), Path('data').resolve(), p)
            self.assertIn(expected['med_shader'], argv)
            self.assertIn(str(expected['med_scale']), argv)
            self.assertIn(expected['med_stretch'], argv)
            self.assertEqual('-psx.shader.goat.slen' in argv, expected['med_shader'] == 'goat')

    def test_keybind_roundtrip_preserves_other_lines(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / 'mednafen.cfg'
            cfg.write_text('sound.volume 80\npsx.input.port1.gamepad.cross keyboard 0x0 14\n', encoding='ascii')
            loaded = med.read_bindings(cfg)
            self.assertEqual(loaded['cross'], 14)
            loaded['cross'] = 29  # Z
            med.write_bindings(loaded, cfg)
            text = cfg.read_text(encoding='ascii')
            self.assertIn('sound.volume 80', text)
            self.assertIn('psx.input.port1.gamepad.cross keyboard 0x0 29', text)
            self.assertEqual(med.read_bindings(cfg)['cross'], 29)


class DifficultyAndCheats(unittest.TestCase):
    def test_presets_and_challenge_enforcement(self):
        p = m.fresh()['profiles']['Default']
        diff.apply_preset(p, 'Nightmare')
        m.check(p)
        self.assertIn('ironman', p['challenges'])
        self.assertFalse(p['states'])
        self.assertFalse(p['auto'])
        argv = med.arguments(Path('mednafen.exe'), Path('game.cue'), Path('bios.bin'), Path('data').resolve(), dict(p, speed=5))
        ff_idx = argv.index('-ffspeed')
        self.assertEqual(argv[ff_idx + 1], '1')
        ini = m.compile_ini(dict(p, states=True, auto=True, speed=5), Path('bios.bin'))
        self.assertIn('FastForwardSpeed = 1', ini)
        self.assertIn('SaveStateOnExit = false', ini)
        self.assertNotIn('Keyboard/F2', ini)

    def test_gameshark_mednafen_and_retroarch_compile(self):
        entries = [
            dict(name='Half Defense', code='8009A5D4 0010\n3009A5D6 0005', enabled=True),
            dict(name='Disabled Code', code='8009A5D8 00FF', enabled=False),
        ]
        diff.check_cheats(entries)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cht = root / 'cheats' / 'psx.cht'
            cht.parent.mkdir(parents=True)
            cht.write_text('R A 2 L 0 80010000 100 User Custom\n', encoding='utf-8')
            enabled = diff.sync_mednafen_cheats(root, entries)
            self.assertTrue(enabled)
            content = cht.read_text(encoding='utf-8')
            self.assertIn('User Custom', content)
            self.assertIn('R A 2 L 0 8009a5d4 10 [Reforged] Half Defense (1)', content)
            self.assertIn('R A 1 L 0 8009a5d6 5 [Reforged] Half Defense (2)', content)
            self.assertNotIn('Disabled Code', content)
            # Clearing removes only Reforged lines
            self.assertFalse(diff.sync_mednafen_cheats(root, []))
            self.assertEqual(cht.read_text(encoding='utf-8').strip(), 'R A 2 L 0 80010000 100 User Custom')

        ra = diff.compile_retroarch_cht(entries)
        self.assertIn('cheats = 1', ra)
        self.assertIn('cheat0_code = "8009A5D4 0010+3009A5D6 0005"', ra)

    def test_legacy_v02_profile_migration(self):
        legacy = {
            'schema': 1,
            'paths': ['', '', 'mednafen.exe'],
            'active': 'Default',
            'recent': [],
            'seconds': 42,
            'profiles': {
                'Default': {
                    'preset': 'Original', 'scale': 1, 'filter': 'Nearest', 'color': 'Unscaled',
                    'features': [], 'speed': 3, 'pad': 'Keyboard + SDL 0', 'fullscreen': False,
                    'stats': False, 'inputs': False, 'mouse': True, 'states': False, 'auto': True,
                }
            },
        }
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / 'profiles.json'
            cfg.write_text(json.dumps(legacy), encoding='utf-8')
            loaded = m.load(cfg)
            p = loaded['profiles']['Default']
            self.assertEqual(p['med_preset'], 'Original')
            self.assertEqual(p['difficulty'], 'Standard')
            self.assertEqual(p['backup_limit'], 15)


class CardQoL(unittest.TestCase):
    def test_slots_copy_delete_and_backup_rotation(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            card = cards.Card(root, med=True)
            card.prepare()
            src_raw = bytes(fixture('Granstream Eon Lv12'))
            dst = card.copy_slot(src_raw, 1, limit=2)
            self.assertEqual(dst, 1)
            slots = card.slots()
            self.assertTrue(slots[0]['used'])
            self.assertEqual(slots[0]['title'], 'Granstream Eon Lv12')
            dst2 = card.copy_slot(src_raw, 1, limit=2)
            self.assertEqual(dst2, 2)
            self.assertEqual(cards.count(cards.read(card.path)), 2)
            card.delete_slot(1, limit=2)
            self.assertEqual(cards.count(cards.read(card.path)), 1)
            self.assertFalse(card.slots()[0]['used'])
            self.assertTrue(card.slots()[1]['used'])
            # Backup rotation kept at most 2 backups
            self.assertLessEqual(len(card.list_backups()), 2)


class Phase1DesktopUI(unittest.TestCase):
    def test_mednafen_graphics_difficulty_and_thumbnails_fit(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            path = root / 'profiles.json'
            runtime = root / 'runtime'
            shots = runtime / 'screenshots'
            shots.mkdir(parents=True)
            for i in range(4):
                Image.new('RGB', (320, 240), (30 * i, 60, 120)).save(shots / f'shot_{i}.png')
            with patch.object(m, 'DATA', runtime), patch.object(m, 'CONFIG', path), \
                 patch.object(m, 'save', lambda db, f=m.save: f(db, path)), \
                 patch.object(m, 'load', lambda f=m.load: f(path)):
                a = app.App()
                self.addCleanup(a.quit_app)
                a.geometry('910x620')
                a.db['paths'] = ['game.cue', 'bios.bin', 'mednafen.exe']
                a.show('Graphics')
                a.change('med_preset', 'CRT')
                self.assertEqual(a.profile['med_shader'], 'goat')
                a.show('Difficulty')
                a.change('difficulty', 'Nightmare')
                self.assertIn('ironman', a.profile['challenges'])
                for page in ('Graphics', 'Difficulty', 'Controls', 'Saves'):
                    a.show(page)
                    a.update()
                    self.assertLessEqual(a.inner.winfo_reqwidth(), a.inner.winfo_width(), page)
                    self.assertLessEqual(a.inner.winfo_reqheight(), a.inner.winfo_height(), page)


if __name__ == '__main__':
    unittest.main()
