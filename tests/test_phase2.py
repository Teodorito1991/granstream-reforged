"""Regression tests for Phase 2: Beetle PSX HW (RetroArch GPL core) backend & UI."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import app
import beetle
import cards
import difficulty as diff
import launch
import mednafen
import profiles as m


class BeetleBackend(unittest.TestCase):
    def test_selection_and_card_isolation(self):
        self.assertTrue(beetle.selected(['game.cue', 'bios.bin', 'C:/retroarch/retroarch.exe']))
        self.assertFalse(beetle.selected(['game.cue', 'bios.bin', 'mednafen.exe']))
        self.assertEqual(m.backend_of(['g.cue', 'b.bin', 'retroarch.exe']), 'beetle')
        with tempfile.TemporaryDirectory() as d:
            data = Path(d).resolve()
            b_card = beetle.card(data, 'Granstream.cue')
            self.assertNotEqual(b_card.path, mednafen.card(data).path)
            self.assertNotEqual(b_card.path, cards.Card(data).path)
            self.assertEqual(b_card.path.name, 'Granstream.srm')

    def test_presets_and_core_options(self):
        p = m.fresh()['profiles']['Default']
        for name, expected in beetle.BEETLE_PRESETS.items():
            m.beetle_preset(p, name)
            m.check(p)
            opts = beetle.compile_core_options(p)
            self.assertIn(f'beetle_psx_hw_internal_resolution = "{expected["beetle_scale"]}"', opts)
            self.assertIn(f'beetle_psx_hw_filter = "{expected["beetle_filter"]}"', opts)
            self.assertIn(f'beetle_psx_hw_pgxp_mode = "{expected["beetle_pgxp"]}"', opts)
            self.assertIn(f'beetle_psx_hw_msaa = "{expected["beetle_msaa"]}"', opts)
        p['beetle_driver'] = 'gl'
        p['fast_boot'] = True
        p['beetle_aspect'] = '21:9'
        p['beetle_scale'] = '16x'
        p['beetle_depth'] = '32bpp'
        p['beetle_ssaa'] = True
        p['beetle_pgxp_vertex'] = True
        p['beetle_gte_oc'] = True
        p['beetle_cd_precache'] = True
        p['beetle_replace_tex'] = True
        p['beetle_dump_tex'] = True
        opts = beetle.compile_core_options(p)
        self.assertIn('beetle_psx_hw_renderer = "hardware_gl"', opts)
        self.assertIn('beetle_psx_hw_internal_resolution = "16x"', opts)
        self.assertIn('beetle_psx_hw_depth = "32bpp"', opts)
        self.assertIn('beetle_psx_hw_super_sampling = "enabled"', opts)
        self.assertIn('beetle_psx_hw_pgxp_vertex = "enabled"', opts)
        self.assertIn('beetle_psx_hw_gte_overclock = "enabled"', opts)
        self.assertIn('beetle_psx_hw_cd_access_method = "precache"', opts)
        self.assertIn('beetle_psx_hw_track_textures = "enabled"', opts)
        self.assertIn('beetle_psx_hw_replace_textures = "enabled"', opts)
        self.assertIn('beetle_psx_hw_dump_textures = "enabled"', opts)
        self.assertIn('beetle_psx_hw_skip_bios = "enabled"', opts)
        self.assertIn('beetle_psx_hw_widescreen_hint = "enabled (21:9)"', opts)

    def test_slang_shader_resolution(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            exe = root / 'retroarch.exe'
            exe.write_bytes(b'ra')
            self.assertIsNone(beetle.shader_path(exe, 'sharpen'))
            shader = root / 'shaders' / 'shaders_slang' / 'sharpen' / 'adaptive-sharpen.slangp'
            shader.parent.mkdir(parents=True)
            shader.write_text('shaders = 1\n', encoding='utf-8')
            resolved = beetle.shader_path(exe, 'sharpen')
            self.assertEqual(resolved, shader)
            argv = beetle.arguments(exe, root / 'g.cue', root / 'ra.cfg', {'fullscreen': False}, shader_file=resolved)
            self.assertIn('--set-shader', argv)
            self.assertIn(shader, argv)

    def test_config_respects_challenges(self):
        p = m.fresh()['profiles']['Default']
        diff.apply_preset(p, 'Nightmare')
        p['speed'] = 5
        p['states'] = True
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            cfg = beetle.compile_config(root, root / 'sys', root / 'sav', root / 'core.cfg', root / 'cheats', p)
            self.assertIn('fastforward_ratio = "1.0"', cfg)
            self.assertIn('input_toggle_fast_forward = "nul"', cfg)
            self.assertIn('input_save_state = "nul"', cfg)
            self.assertIn('input_load_state = "nul"', cfg)
            self.assertIn('input_player1_analog_dpad_mode = "1"', cfg)

    def test_verify_requires_core_dll(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            cue = root / 'game.cue'
            bios = root / 'scph5501.bin'
            exe = root / 'ra' / 'retroarch.exe'
            exe.parent.mkdir(parents=True)
            cue.write_text('FILE "game.bin" BINARY\n', encoding='utf-8')
            bios.write_bytes(bytes(524288))
            exe.write_bytes(b'ra')
            data = root / 'runtime'
            with patch.object(launch, 'validate'), patch.object(mednafen, 'BIOS', launch.digest(bios)):
                with self.assertRaisesRegex(ValueError, 'Missing Beetle PSX HW core'):
                    beetle.verify([str(cue), str(bios), str(exe)], data)
                core = exe.parent / 'cores' / beetle.CORE_NAME
                core.parent.mkdir(parents=True)
                core.write_bytes(b'dll')
                res = beetle.verify([str(cue), str(bios), str(exe)], data)
                self.assertEqual(res[0], exe)

    def test_run_stages_bios_config_and_card_without_draft_cheats(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            data = root / 'runtime'
            exe = root / 'ra' / 'retroarch.exe'
            core = exe.parent / 'cores' / beetle.CORE_NAME
            core.parent.mkdir(parents=True)
            exe.write_bytes(b'ra')
            core.write_bytes(b'dll')
            cue = root / 'Granstream.cue'
            cue.write_text('cue', encoding='utf-8')
            bios = root / 'my_us_bios.bin'
            bios.write_bytes(b'verified-bios')
            p = m.fresh()['profiles']['Default']
            p['custom_cheats'] = [dict(name='Cond Balance', code='D0065BCE FFEE+8009A5D4 0010', enabled=True)]
            paths = [str(cue), str(bios), str(exe)]
            with patch.object(m, 'HOME', root), patch.object(m, 'verify', return_value=(exe, cue, bios, data)), \
                 patch.object(mednafen, 'BIOS', launch.digest(bios)), \
                 patch.object(beetle.subprocess, 'call', return_value=0) as call:
                m.run(paths, p)
                argv = call.call_args.args[0]
                self.assertEqual(argv[0], exe)
                self.assertIn('-L', argv)
                self.assertIn(core, argv)
                self.assertTrue((data / 'beetle/system/scph5501.bin').is_file())
                self.assertTrue((data / 'beetle/retroarch.cfg').is_file())
                self.assertTrue((data / 'beetle/retroarch-core-options.cfg').is_file())
                self.assertEqual(list(data.rglob('*.cht')), [])
                self.assertIn('apply_cheats_after_load = "false"', (data / 'beetle/retroarch.cfg').read_text())
                self.assertTrue(beetle.card(data, cue).path.is_file())

    def test_gameplay_modifiers_and_conflicts(self):
        p = m.fresh()['profiles']['Default']
        p['gameplay_mods'] = ['low_hp_cap', 'no_grind_gp']
        m.check(p)
        eff = diff.effective_cheats(p)
        self.assertEqual(len(eff), 2)
        ra = diff.compile_retroarch_cht(eff)
        self.assertIn('D30C0F04 000F+800C0F04 000F', ra)
        self.assertIn('801C915C 869F+801C915E 0001', ra)
        med_lines = diff.compile_mednafen_lines(eff)
        self.assertEqual(len(med_lines), 3)
        # Practice HP conflicts with low_hp_cap and with ironman
        with self.assertRaises(ValueError):
            m.check(dict(p, gameplay_mods=['low_hp_cap', 'practice_hp']))
        with self.assertRaises(ValueError):
            m.check(dict(p, challenges=['ironman', 'no_states', 'no_ff'], gameplay_mods=['practice_hp']))

    def test_rewind_modern_controls_turbo_caps_shader_and_guide(self):
        import guide
        p = m.fresh()['profiles']['Default']
        p.update(
            beetle_rewind=True, control_scheme='Modern Action', turbo_attack=True,
            cap_hp=12, cap_def=8, cap_mp=15,
            gameplay_mods=['all_weapons', 'inf_mp'],
            guide_done=['c_spirit', 'm_shields'],
        )
        m.check(p)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            cfg = beetle.compile_config(root, root / 'sys', root / 'sav', root / 'core.cfg', root / 'cheats', p)
            self.assertIn('rewind_enable = "true"', cfg)
            self.assertIn('input_rewind = "r"', cfg)
            self.assertIn('input_player1_turbo = "t"', cfg)
            self.assertIn('input_player1_up = "w"', cfg)
            self.assertIn('input_player1_b = "j"', cfg)
            self.assertIn('input_turbo_mode = "3"', cfg)
            self.assertIn('input_duty_cycle = "3"', cfg)
            # Veteran/Ironman locks out rewind
            vet = dict(p, challenges=['no_states'], gameplay_mods=[])
            cfg_vet = beetle.compile_config(root, root / 'sys', root / 'sav', root / 'core.cfg', root / 'cheats', vet)
            self.assertIn('rewind_enable = "false"', cfg_vet)
            self.assertIn('input_rewind = "nul"', cfg_vet)
        # Built-in Reforged Cinematic Slang shader resolves directly from repo
        builtin = beetle.shader_path(Path('retroarch.exe'), 'reforged-cinematic')
        self.assertIsNotNone(builtin)
        self.assertTrue(builtin.is_file())
        # Custom caps compile cleanly into effective cheats
        ra_cht = diff.compile_retroarch_cht(diff.effective_cheats(p))
        self.assertIn('800C0F04 000C', ra_cht)
        self.assertIn('80095C98 0008', ra_cht)
        self.assertIn('801C981E 000F', ra_cht)
        self.assertIn('801C9140 FFFF', ra_cht)
        # Guide progress counter
        done_n, total_n = guide.progress_count(p['guide_done'])
        self.assertEqual(done_n, 2)
        self.assertGreater(total_n, 10)


class BeetleDesktopUI(unittest.TestCase):
    def test_beetle_layout_all_pages_fit_minimum_size(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            path = root / 'profiles.json'
            with patch.object(m, 'DATA', root / 'runtime'), patch.object(m, 'CONFIG', path), \
                 patch.object(m, 'save', lambda db, f=m.save: f(db, path)), \
                 patch.object(m, 'load', lambda f=m.load: f(path)):
                a = app.App()
                self.addCleanup(a.quit_app)
                a.geometry('910x620')
                a.db['paths'] = ['Granstream.cue', 'scph5501.bin', 'retroarch.exe']
                a.show('Graphics')
                a.change('beetle_preset', 'Remastered')
                self.assertEqual(a.profile['beetle_scale'], '8x')
                self.assertEqual(a.profile['beetle_cpu'], '120%')
                for page in ['Setup'] + app.PAGES:
                    a.show(page)
                    a.update()
                    if page != 'Home':
                        self.assertLessEqual(a.inner.winfo_reqwidth(), a.inner.winfo_width(), page)
                        self.assertLessEqual(a.inner.winfo_reqheight(), a.inner.winfo_height(), page)


if __name__ == '__main__':
    unittest.main()
