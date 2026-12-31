"""Regression coverage for Phase 2 isolation, accessibility and compatibility."""
import copy
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import beetle
import cards
import difficulty as diff
import mednafen
import profiles as m
from test_cards import fixture


class Candidate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = self.root / 'profile'
        self.p = copy.deepcopy(m.DEFAULT)
        self.cue = self.root / 'Game.cue'

    def test_story_and_custom(self):
        diff.apply_preset(self.p, 'Story')
        self.assertEqual(self.p['focus_speed'], 50)
        self.assertFalse(diff.effective_cheats(self.p))
        for speed in [25, 50, 75, 100]:
            p = dict(self.p, focus_speed=speed)
            cfg = beetle.compile_config(*([self.root]*5), p)
            self.assertIn(f'slowmotion_ratio = "{100/speed:.6f}"', cfg)
            key = 'f7' if speed != 100 else 'nul'
            self.assertIn(f'input_hold_slowmotion = "{key}"', cfg)
            args = mednafen.arguments(self.root/'mednafen.exe', self.cue, 'bios', self.data, p)
            self.assertEqual(float(args[args.index('-sfspeed')+1]), speed/100)
        with self.assertRaises(ValueError):
            m.check(dict(self.p, focus_speed=0))

    def test_classic_rollback(self):
        self.p.update(gameplay_mods=['all_weapons'], cap_hp=2, turbo_attack=True, fast_boot=True,
                      crisp_sprites=True, beetle_replace_tex=True, guide_done=['c_spirit'])
        original = m.original(self.p)
        self.assertTrue(self.p['turbo_attack'])
        self.assertEqual(original['guide_done'], ['c_spirit'])
        self.assertEqual(original['beetle_cpu'], '100%(native)')
        self.assertEqual(original['beetle_aspect'], '4:3')
        self.assertFalse(diff.effective_cheats(original))
        self.assertFalse(any(original[k] for k in ('turbo_attack','fast_boot','crisp_sprites',
                                                   'beetle_gte_oc','beetle_replace_tex','beetle_rewind')))

    def test_legacy_and_conflicts(self):
        p = m.migrate_profile({'beetle_preset':'Remastered','cap_hp':10})
        self.assertEqual(p['focus_speed'], 100)
        self.assertEqual(p['beetle_shader'], 'reforged-cinematic')
        p.update(beetle_driver='gl', beetle_replace_tex=True, focus_speed=25,
                 challenges=['no_states','no_ff'], beetle_rewind=True, states=True)
        current, notes = m.resolve(p, 'beetle')
        self.assertTrue(p['beetle_replace_tex'])
        self.assertFalse(current['beetle_replace_tex'] or current['states'] or current['beetle_rewind'])
        self.assertEqual(current['focus_speed'], 100)
        self.assertEqual(current['beetle_cpu'], '100%(native)')
        self.assertTrue(any('drafts' in s for s in notes))

    def test_no_ram_writes(self):
        for backend in ('beetle', 'mednafen'):
            for mod in diff.MODIFIERS:
                p = dict(self.p, gameplay_mods=[mod], cap_mp=9, custom_cheats=[
                    dict(name='Old',code='80010000 0001',enabled=True)])
                settings, _ = m.resolve(p,backend)
                self.assertEqual(diff.effective_cheats(settings),[])
        for key in ('serial','track','schema','backends'):
            with patch.dict(diff.MANIFEST,{key:'bad'}), self.assertRaises(ValueError):
                m.resolve(self.p,'beetle')
        with self.assertRaises(ValueError):
            m.resolve(self.p,'unknown')

    def test_sprite_filter_and_core_guard(self):
        exe = self.root/'retroarch.exe'
        core = beetle.core_path(exe)
        core.parent.mkdir()
        exe.write_bytes(b'wrong')
        core.write_bytes(b'old')
        with self.assertRaisesRegex(ValueError,'RetroArch'):
            beetle.check_build(exe,self.p)
        with patch.object(beetle,'FRONTEND_SHA256',beetle.launch.digest(exe)):
            with self.assertRaisesRegex(ValueError,'Incompatible'):
                beetle.check_build(exe,self.p)
            for active,expected in [(False,'disabled'),(True,'all')]:
                opts=beetle.compile_core_options(dict(self.p,crisp_sprites=active))
                self.assertIn(f'filter_exclude_sprite = "{expected}"',opts)
                core.write_bytes(opts.encode())
                beetle.check_build(exe,self.p)

    def test_migration_both_cards_occupied(self):
        slot = beetle.card(self.data, self.cue)
        old = slot.path.parent / beetle.CORE_LABEL / slot.path.name
        cards.atomic(old, fixture('Old crystal'))
        cards.atomic(slot.path, fixture('New crystal'))
        self.assertFalse(beetle.adopt_sorted_card(slot))
        self.assertEqual(slot.slots()[0]['title'], 'New crystal')
        self.assertEqual(slot.list_backups()[0]['summary'], 'Old crystal')

    def practice(self, med, fail):
        exe = self.root / ('mednafen.exe' if med else 'retroarch.exe')
        bios = self.root / 'bios'
        bios.write_bytes(b'test')
        slot = mednafen.card(self.data) if med else beetle.card(self.data, self.cue)
        cards.atomic(slot.path, fixture('Main progress'))
        cfg = self.root/'mednafen.cfg'
        cfg.write_text('filesys.path_state original\npsx.input.port1.gamepad.start keyboard 0x0 40\n')
        snapshots = []
        def check(args, **kw):
            if med:
                home = Path(kw['env']['MEDNAFEN_HOME'])
                self.assertNotEqual(home,exe.parent)
                self.assertNotIn('original',(home/'mednafen.cfg').read_text())
                self.assertEqual(args[args.index('-cheats')+1],'0')
                (home/'session.log').write_text('Using module: psx   Initializing video')
                target = mednafen.card(home.parent)
            else:
                root = args[args.index('--config')+1].parent.parent
                target = beetle.card(root,self.cue)
                self.assertIn('dump_textures = "disabled"',(root/'beetle/retroarch-core-options.cfg').read_text())
            self.assertEqual(target.slots()[0]['title'],'Old backup')
            target.path.write_bytes(fixture('Sacrificial'))
            snapshots.append(target.path)
            return int(fail)
        with patch.object(m,'verify',return_value=(exe,self.cue,bios,self.data)), patch.object(beetle.subprocess,'call',side_effect=check):
            self.p.update(beetle_dump_tex=True, gameplay_mods=['low_mp'])
            args = ([str(self.cue),str(bios),str(exe)], self.p, bytes(fixture('Old backup')))
            if fail:
                with self.assertRaisesRegex(ValueError,'failed|error'):
                    m.run(*args)
            else:
                m.run(*args)
        self.assertEqual(len(snapshots),1)
        self.assertFalse(snapshots[0].exists())
        self.assertEqual(cards.read(slot.path), fixture('Main progress'))
        self.assertIn('original',cfg.read_text())
        self.assertFalse(slot.list_backups())

    def test_beetle_rehearsal(self):
        self.practice(False,False)

    def test_med_rehearsal(self):
        self.practice(True,False)

    def test_failed_rehearsals(self):
        self.practice(False,True)
        self.practice(True,True)
