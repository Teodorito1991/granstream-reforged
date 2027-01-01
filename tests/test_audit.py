"""Regression tests for the v0.3.0 audit: one test per fixed defect."""
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import app
import beetle
import cards
import difficulty as diff
import guide
import mednafen as med
import profiles as m
import textures as tex
from test_cards import fixture


def folder(test):
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    return Path(tmp.name).resolve()


def settings(text):
    return dict(line.split(' = ', 1) for line in text.splitlines())


def named_card(*names):
    """A card with one save per slot, each stored under the given game filename."""
    raw = bytearray(cards.blank())
    for i, name in enumerate(names, 1):
        n = i * 128
        frame = bytearray(fixture()[128:256])
        frame[10:31] = name.ljust(21, b'\0')
        frame[127] = cards.reduce(cards.xor, frame[:127])
        raw[n:n + 128] = frame
        raw[i * 8192:i * 8192 + 2] = b'SC'
    return bytes(raw)


class RetroArchConfig(unittest.TestCase):
    def setUp(self):
        self.root = folder(self)
        self.p = m.fresh()['profiles']['Default']

    def config(self, **changes):
        return settings(beetle.compile_config(self.root, self.root / 'sys', self.root / 'sav', self.root / 'core.cfg',
                                              self.root / 'cheats', dict(self.p, **changes)))

    def test_windows_audio_driver(self):
        self.assertEqual(self.config()['audio_driver'], '"xaudio"')

    def test_video_driver_can_load_slang(self):
        for choice, driver, renderer in (('vulkan', 'vulkan', 'hardware_vk'), ('gl', 'glcore', 'hardware_gl')):
            self.assertEqual(self.config(beetle_driver=choice)['video_driver'], f'"{driver}"')
            opts = settings(beetle.compile_core_options(dict(self.p, beetle_driver=choice)))
            self.assertEqual(opts['beetle_psx_hw_renderer'], f'"{renderer}"')

    def test_aspect_index_and_core_hint(self):
        for aspect, index, hint in (('4:3', '0', 'disabled'), ('16:9', '1', 'enabled (16:9)'), ('21:9', '4', 'enabled (21:9)')):
            self.assertEqual(self.config(beetle_aspect=aspect)['aspect_ratio_index'], f'"{index}"')
            opts = settings(beetle.compile_core_options(dict(self.p, beetle_aspect=aspect)))
            self.assertEqual(opts['beetle_psx_hw_widescreen_hint'], f'"{hint}"')

    def test_core_options_and_card_location_are_ours(self):
        cfg = self.config()
        self.assertEqual(cfg['global_core_options'], '"true"')
        self.assertEqual(cfg['sort_savefiles_enable'], '"false"')
        self.assertEqual(cfg['cheat_database_path'], f'"{(self.root / "cheats").as_posix()}"')

    def test_no_key_drives_two_functions(self):
        for scheme in m.CHOICES['control_scheme']:
            cfg = self.config(control_scheme=scheme, states=True, beetle_rewind=True, turbo_attack=True)
            keys = [v for k, v in cfg.items() if k.startswith('input_') and v != '"nul"'
                    and not k.endswith(('_mode', '_period', '_cycle', '_button'))]
            self.assertEqual(len(keys), len(set(keys)), scheme)

    def test_challenge_locks_states_and_rewind(self):
        cfg = self.config(states=True, beetle_rewind=True, challenges=['no_states'])
        self.assertEqual((cfg['input_save_state'], cfg['input_load_state'], cfg['input_rewind']), ('"nul"',) * 3)
        self.assertEqual(cfg['quick_menu_show_save_load_state'], '"false"')

    def test_hd_presets_do_not_downsample(self):
        for name in ('Remastered', 'Ultra 4K'):
            m.beetle_preset(self.p, name)
            self.assertFalse(self.p['beetle_ssaa'], name)

    def test_cpu_value_matches_core_option(self):
        opts = settings(beetle.compile_core_options(dict(self.p, beetle_cpu='100%(native)')))
        self.assertEqual(opts['beetle_psx_hw_cpu_freq_scale'], '"100%"')

    def test_log_needs_verbose(self):
        argv = beetle.arguments(Path('retroarch.exe'), Path('g.cue'), Path('r.cfg'), self.p, log_file=Path('r.log'))
        self.assertEqual(argv[argv.index('--log-file') - 1], '--verbose')

    def test_sorted_card_is_recovered_once(self):
        slot = beetle.card(self.root, 'Game.cue')
        slot.prepare()
        stray = slot.path.parent / 'Beetle PSX HW' / slot.path.name
        cards.atomic(stray, bytes(fixture('Eon Lv9')))
        self.assertTrue(beetle.adopt_sorted_card(slot))
        self.assertEqual(slot.slots()[0]['title'], 'Eon Lv9')
        self.assertFalse(stray.exists())
        self.assertEqual(len(list(stray.parent.glob('*.adopted'))), 1)
        self.assertFalse(beetle.adopt_sorted_card(slot))

    def test_blank_sorted_card_never_replaces_progress(self):
        slot = beetle.card(self.root, 'Game.cue')
        cards.atomic(slot.path, bytes(fixture()))
        cards.atomic(slot.path.parent / 'Beetle PSX HW' / slot.path.name, cards.blank())
        self.assertFalse(beetle.adopt_sorted_card(slot))
        self.assertEqual(cards.count(cards.read(slot.path)), 1)


class CheatFiles(unittest.TestCase):
    def test_caps_are_conditional(self):
        self.assertEqual(diff.cap_code(0x0C0F04, 12), 'D30C0F04 000C\n800C0F04 000C')
        line, condition = diff.compile_mednafen_lines([dict(name='Cap', code=diff.cap_code(0x0C0F04, 12), enabled=True)])[0]
        self.assertEqual(line, 'R A 2 L 0 000c0f04 000c [Reforged] Cap')
        self.assertEqual(condition, '2 L 0x000c0f04 > 0x000c')
        for key in ('low_hp_cap', 'glass_cannon', 'low_mp'):
            self.assertTrue(diff.MODIFIERS[key]['code'].startswith('D3'), key)

    def test_every_cheat_has_a_section_and_condition_line(self):
        root = folder(self)
        diff.sync_mednafen_cheats(root, [dict(name='A', code='80010000 0001\n30010002 0002', enabled=True)])
        lines = (root / 'cheats/psx.cht').read_text(encoding='utf-8').splitlines()
        self.assertEqual(lines[0], f'[{diff.MED_DISC_MD5}]')
        self.assertEqual(lines[2::2], ['', ''])
        self.assertTrue(all(line.startswith('R A') for line in lines[1::2]))

    def test_other_games_and_old_lines(self):
        root = folder(self)
        cht = root / 'cheats/psx.cht'
        other = '[' + 'a' * 32 + '] Other Game\nR A 1 L 0 00000001 01 Lives\n\n'
        cards.atomic(cht, ('R A 2 L 0 8009a5d4 10 [Reforged] Old\n' + other).encode())
        self.assertFalse(diff.sync_mednafen_cheats(root, []))
        self.assertEqual(cht.read_text(encoding='utf-8'), other)

    def test_unsupported_and_dangling_codes(self):
        for code in ('D4000000 0001\n80010000 0001', 'D0010000 0001'):
            with self.assertRaises(ValueError):
                diff.compile_mednafen_lines([dict(name='Bad', code=code, enabled=True)])

    def test_named_preset_switches_off_caps_and_codes(self):
        p = dict(m.fresh()['profiles']['Default'], cap_hp=5, custom_cheats=[dict(name='x', code='80010000 0001', enabled=True)])
        diff.apply_preset(p, 'Standard')
        self.assertEqual(diff.effective_cheats(p), [])
        self.assertEqual(len(p['custom_cheats']), 1)


class MednafenConfig(unittest.TestCase):
    def test_bindings_keep_gamepad_and_unicode(self):
        cfg = folder(self) / 'mednafen.cfg'
        cfg.write_bytes('filesys.path_snap C:\\Usuários\\Eon\n'
                        'psx.input.port1.gamepad.cross keyboard 0x0 14 || joystick 0x03 button_0\n'.encode())
        med.write_bindings(dict(med.DEFAULT_KEYS, cross=29), cfg)
        text = cfg.read_text(encoding='utf-8')
        self.assertIn('Usuários', text)
        self.assertIn('gamepad.cross keyboard 0x0 29 || joystick 0x03 button_0', text)

    def test_state_keys_lock_and_return(self):
        cfg = folder(self) / 'mednafen.cfg'
        cfg.write_text('command.save_state keyboard 0x0 99\n')
        self.assertEqual(med.state_arguments(cfg, False), [])
        self.assertEqual(med.state_arguments(cfg, True)[:2], ['-command.save_state', ''])
        cfg.write_text('command.save_state \ncommand.load_state\n')
        self.assertEqual(med.state_arguments(cfg, False)[1::2], [med.STATE_KEYS['save_state'], med.STATE_KEYS['load_state']])

    def test_goat_scanlines_are_not_doubled(self):
        p = dict(m.DEFAULT, med_shader='goat', med_scanlines=50)
        argv = med.arguments(Path('mednafen.exe'), Path('g.cue'), Path('b.bin'), folder(self), p)
        self.assertEqual(argv[argv.index('-psx.scanlines') + 1], '0')
        self.assertEqual(argv[argv.index('-psx.shader.goat.slen') + 1], '1')


class CardSafety(unittest.TestCase):
    def setUp(self):
        self.root = folder(self)
        self.card = beetle.card(self.root, 'Game.cue')

    def test_title_stops_at_nul(self):
        block = bytearray(8192)
        block[4:14] = 'エオン'.encode('cp932') + b'\0\x81\x40x'
        self.assertEqual(cards.decode_title(bytes(block)), 'エオン')

    def test_backups_survive_a_frozen_clock(self):
        cards.atomic(self.card.path, bytes(fixture()))
        with patch.object(cards.time, 'time_ns', return_value=1):
            for _ in range(3):
                self.card.backup()
        self.assertEqual(len(self.card.list_backups()), 3)

    def test_launch_backups_do_not_rotate_out_progress(self):
        self.card.prepare()
        self.card.backup(limit=2, routine=True)
        self.assertEqual(self.card.list_backups(), [])
        cards.atomic(self.card.path, bytes(fixture()))
        for _ in range(5):
            self.card.backup(limit=2, routine=True)
        self.assertEqual(len(self.card.list_backups()), 1)

    def test_backends_rotate_separately(self):
        other = med.card(self.root)
        for card in (self.card, other):
            cards.atomic(card.path, bytes(fixture()))
        other.backup(limit=1)
        for _ in range(3):
            self.card.backup(limit=1)
        self.assertEqual([len(c.list_backups()) for c in (self.card, other)], [1, 1])

    def test_occupied_slot_needs_overwrite(self):
        raw = named_card(b'BISLUS-00597granA', b'BISLUS-00597granB')
        cards.atomic(self.card.path, raw)
        with self.assertRaisesRegex(ValueError, 'already'):
            self.card.copy_slot(raw, 1, dst_slot=2)
        self.assertEqual(self.card.copy_slot(raw, 1, dst_slot=2, overwrite=True), 2)

    def test_second_copy_gets_its_own_name(self):
        raw = named_card(b'BISLUS-00597granA')
        cards.atomic(self.card.path, raw)
        dst = self.card.copy_slot(raw, 1)
        now = cards.read(self.card.path)
        self.assertEqual([cards.save_name(now, i) for i in (1, dst)], [b'BISLUS-00597granA', b'BISLUS-00597granB'])

    def test_restore_over_damaged_card(self):
        good = self.root / 'good.mcd'
        good.write_bytes(bytes(fixture()))
        self.card.path.parent.mkdir()
        self.card.path.write_bytes(b'broken')
        self.card.restore(good)
        self.assertEqual(self.card.prepare(), 1)
        self.assertEqual(next(self.card.backups.glob('*.damaged')).read_bytes(), b'broken')


class ProfileMigration(unittest.TestCase):
    def test_duckstation_profile_becomes_beetle(self):
        path = folder(self) / 'profiles.json'
        old = dict(m.DEFAULT, preset='Enhanced', scale=2, filter='Nearest', color='Unscaled', features=['wide'],
                   pad='Keyboard', inputs=False, mouse=True, auto=True, beetle_ssaa=True, guide_done=['c_spirit'])
        path.write_text(m.json.dumps(dict(m.fresh(), paths=['g.cue', 'b.bin', 'C:/x/duckstation-qt-x64-ReleaseLTCG.exe'],
                                          profiles={'Default': old}, seconds=7)))
        db = m.load(path)
        self.assertIn(m.backend_of(db['paths']), ('beetle', 'mednafen'))
        self.assertEqual(db['paths'][:2], ['g.cue', 'b.bin'])
        p = db['profiles']['Default']
        self.assertEqual(set(p), set(m.DEFAULT))
        self.assertEqual(p['guide_done'], ['c_spirit'])
        self.assertFalse(p['beetle_ssaa'])  # named presets follow their current definition

    def test_custom_values_survive(self):
        p = m.migrate_profile(dict(m.DEFAULT, beetle_preset='Custom', beetle_ssaa=True, beetle_scale='2x'))
        self.assertTrue(p['beetle_ssaa'])
        self.assertEqual(p['beetle_scale'], '2x')

    def test_negative_time_is_rejected(self):
        path = folder(self) / 'profiles.json'
        path.write_text(m.json.dumps(dict(m.fresh(), seconds=-1)))
        with self.assertRaises(ValueError):
            m.load(path)


class TexturePack(unittest.TestCase):
    def setUp(self):
        self.root = folder(self)
        self.src, self.dst = self.root / 'dump', self.root / 'hd'
        self.src.mkdir()

    def dump(self, n, size=8):
        for i in range(n):
            Image.new('RGBA', (size, size), (90, 60, 30, 255)).save(self.src / f'{i:03}.png')

    def test_alpha_stays_tri_state(self):
        img = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
        img.paste((200, 100, 50, 255), (8, 8, 24, 24))
        img.paste((10, 200, 50, 127), (12, 12, 20, 20))
        for q in (25, 50, 100):
            alphas = {a for _, a in tex.upgrade_image(img, q).getchannel('A').getcolors()}
            self.assertEqual(alphas, {0, 127, 255}, q)

    def test_no_dark_halo(self):
        img = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
        img.paste((220, 220, 220, 255), (8, 8, 24, 24))
        out = tex.upgrade_image(img, 100)
        self.assertGreater(min(px[0] for px in out.get_flattened_data() if px[3]), 190)

    def test_cancel_and_unreadable(self):
        self.dump(5)
        (self.src / '001.png').write_bytes(b'not a png')
        report, seen = {}, []
        n = tex.build_pack(self.src, self.dst, 50, progress=lambda *s: seen.append(s), report=report, cancelled=lambda: len(seen) == 3)
        self.assertEqual((n, len(seen)), (2, 3))
        self.assertEqual(report, dict(kept=0, failed=1, cancelled=True))
        self.assertEqual(list(self.dst.rglob('*.partial')), [])

    def test_hand_made_textures_are_kept(self):
        self.dump(2)
        self.dst.mkdir()
        Image.new('RGBA', (64, 64), (1, 2, 3, 255)).save(self.dst / '000.png')
        self.assertEqual(tex.unmarked(self.src, self.dst), 1)
        report = {}
        self.assertEqual(tex.build_pack(self.src, self.dst, 50, report=report), 1)
        self.assertEqual(report['kept'], 1)
        self.assertEqual(tex.build_pack(self.src, self.dst, 100), 1)  # its own output is rebuilt
        self.assertEqual(tex.build_pack(self.src, self.dst, 100, overwrite=True), 2)
        self.assertEqual(tex.unmarked(self.src, self.dst), 0)


class Windows(unittest.TestCase):
    """Dialogs with full lists at the minimum window size, on both backends."""

    def setUp(self):
        self.root = folder(self)
        path = self.root / 'profiles.json'
        for p in (patch.object(m, 'DATA', self.root / 'runtime'), patch.object(m, 'CONFIG', path),
                  patch.object(m, 'save', lambda db, f=m.save: f(db, path)),
                  patch.object(m, 'load', lambda f=m.load: f(path))):
            p.start()
            self.addCleanup(p.stop)
        self.a = app.App()
        self.addCleanup(self.a.quit_app)
        self.a.geometry('910x620')
        self.a.db['paths'] = [str(self.root / 'Game.cue'), 'bios.bin', 'retroarch.exe']
        self.a.show('Saves')
        self.a.update()

    def window(self):
        self.a.update()
        found = [w for w in self.a.winfo_children() if isinstance(w, app.tk.Toplevel)]
        self.assertEqual(len(found), 1)
        return found[0]

    def press(self, win, text):
        for w in app.descendants(win):
            if isinstance(w, app.tk.Button) and text in w['text']:
                w.invoke()
                self.a.update()
                return
        self.fail(f'No button {text}')

    def until(self, ready):
        end = time.monotonic() + 15
        while not ready() and time.monotonic() < end:
            time.sleep(.01)
            self.a.update()
        self.assertTrue(ready())

    def assert_usable(self, win):
        """Everything is inside the window or inside a list that scrolls to its last row."""
        win.update()
        canvases = [w for w in app.descendants(win) if isinstance(w, app.tk.Canvas)]
        for w in app.descendants(win):
            if any(str(w).startswith(str(c) + '.') for c in canvases):
                continue
            self.assertLessEqual(w.winfo_rooty() + w.winfo_height(), win.winfo_rooty() + win.winfo_height(), w)
            self.assertLessEqual(w.winfo_rootx() + w.winfo_width(), win.winfo_rootx() + win.winfo_width(), w)
        for c in canvases:
            inner = c.winfo_children()[0]
            self.assertLessEqual(inner.winfo_reqwidth(), c.winfo_width())
            c.yview_moveto(1)
            win.update()
            self.assertLessEqual(inner.winfo_rooty() + inner.winfo_height(), c.winfo_rooty() + c.winfo_height() + 1)

    def test_practice_confirmation_and_report(self):
        card = self.a.active_card()
        raw = bytes(fixture('Crystal'))
        cards.atomic(card.path, raw)
        with patch.object(app.msg, 'askyesno', return_value=False), patch.object(m, 'run') as run:
            self.a.practice(card.path)
            run.assert_not_called()
        with patch.object(app.msg, 'askyesno', return_value=True), patch.object(m, 'run', return_value=45) as run:
            self.a.practice(card.path)
            self.until(lambda: not self.a.busy)
            self.assertEqual(run.call_args.kwargs['rehearsal'], raw)
            self.assertEqual(self.a.db['seconds'], 0)
        self.a.show('Difficulty')
        self.a.change('difficulty', 'Story')
        self.a.report()
        self.a.update()
        self.assert_usable(self.window())

    def test_dialog_survives_its_own_change(self):
        self.a.open_modifiers()
        win = self.window()
        self.press(win, diff.MODIFIERS['low_hp_cap']['label'])
        self.assertTrue(win.winfo_exists())
        self.assertEqual(self.a.profile['gameplay_mods'], ['low_hp_cap'])
        self.press(win, diff.MODIFIERS['low_hp_cap']['label'])
        self.assertEqual(self.a.profile['gameplay_mods'], [])

    def test_full_lists_fit_and_scroll(self):
        card = self.a.active_card()
        raw = bytearray(named_card(*[b'BISLUS-00597gran' + bytes([65 + i]) for i in range(15)]))
        cards.atomic(card.path, bytes(raw))
        for _ in range(25):
            card.backup()
        shots = m.DATA / 'screenshots'
        shots.mkdir()
        for i in range(50):
            Image.new('RGB', (64, 48), (i, 60, 120)).save(shots / f'{i}.png')
        self.a.profile['custom_cheats'] = [dict(name=f'Code number {i} with a long name', code='80010000 0001+' * 3 + '80010000 0001', enabled=True)
                                           for i in range(14)]
        for open_it, rows in ((self.a.open_slots, 15), (self.a.open_backups, 25), (self.a.open_cheats, 14),
                              (self.a.open_modifiers, len(diff.MODIFIERS)), (self.a.open_guide, guide.progress_count([])[1]),
                              (lambda: self.a.open_gallery(sorted(shots.glob('*.png'))), 50),
                              (self.a.open_caps, 0), (self.a.open_beetle_advanced, 0), (self.a.open_texture_studio, 0), (self.a.open_asset_lab, 0)):
            open_it()
            win = self.window()
            if rows == 50:
                self.until(lambda: len(win._refs) == 50)
            self.assert_usable(win)
            if rows:
                inner = next(w for w in app.descendants(win) if isinstance(w, app.tk.Canvas)).winfo_children()[0]
                self.assertGreaterEqual(len([w for w in app.descendants(inner) if isinstance(w, app.tk.Button)]), rows)
            win.event_generate('<Escape>')
            win.destroy() if win.winfo_exists() else None
            self.a.update()

    def test_both_backends_fit_every_page(self):
        for exe in ('retroarch.exe', 'mednafen.exe'):
            self.a.db['paths'][2] = exe
            for page in ['Setup'] + app.PAGES[1:]:
                self.a.show(page)
                self.a.update()
                for need, have in ((self.a.inner.winfo_reqwidth(), self.a.inner.winfo_width()),
                                   (self.a.inner.winfo_reqheight(), self.a.inner.winfo_height())):
                    self.assertLessEqual(need, have, (page, exe))

    def test_guide_opens_once_and_keeps_progress_on_reset(self):
        self.a.open_guide()
        first = self.window()
        self.a.open_guide()
        self.assertIs(self.window(), first)
        self.press(first, '○')
        done = self.a.profile['guide_done']
        self.assertEqual(len(done), 1)
        self.a.defaults()
        self.assertEqual(self.a.profile['guide_done'], done)

    def test_build_runs_in_background_and_cancels(self):
        src = tex.dump_dir(self.a.db['paths'][0])
        src.mkdir()
        for i in range(4):
            Image.new('RGBA', (8, 8), (90, 60, 30, 255)).save(src / f'{i}.png')
        self.a.profile['beetle_tex_quality'] = 50
        self.a.profile['beetle_driver'] = 'gl'
        ui, step, seen = threading.get_ident(), threading.Semaphore(0), []
        real = tex.upgrade_image

        def slow(img, quality):
            if threading.get_ident() != ui:
                seen.append(quality)
                step.acquire(timeout=10)
            return real(img, quality)

        texts = lambda: ' '.join(w['text'] for w in app.descendants(win) if isinstance(w, app.tk.Label))
        with patch.object(tex, 'upgrade_image', slow), patch.object(tex, 'find_esrgan', return_value=None):
            self.a.open_texture_studio()
            win = self.window()
            self.press(win, 'Build')
            self.until(lambda: seen)
            step.release()
            self.until(lambda: 'Upgrading 1 / 4' in texts())
            self.press(win, 'Cancel')
            step.release(9)
            self.until(lambda: 'Cancelled. 2' in texts())
            self.assertFalse(self.a.profile['beetle_replace_tex'])
            self.press(win, 'Build')
            self.until(lambda: 'Upgraded 4' in texts())
            self.assertTrue(self.a.profile['beetle_replace_tex'])
            self.assertEqual(self.a.profile['beetle_driver'], 'vulkan')
            # Closing the window stops a running build.
            self.a._build.join(5)
            step = threading.Semaphore(0)
            seen.clear()
            self.press(win, 'Build')
            self.until(lambda: seen)
            win.destroy()
            step.release(9)
            self.a._build.join(5)
            self.assertEqual(len(seen), 1)
            time.sleep(.1)
            self.a.update()

    def test_invalid_cap_is_explained(self):
        self.a.open_caps()
        win = self.window()
        box = next(w for w in app.descendants(win) if isinstance(w, app.tk.Spinbox))
        box.delete(0, 'end')
        box.insert(0, 'abc')
        with self.assertLogs(level='ERROR'), patch.object(app.msg, 'showerror') as error:
            self.press(win, 'Save caps')
        self.assertIn('whole numbers', error.call_args.args[1])
        self.assertTrue(win.winfo_exists())

    def test_enter_opens_capture_without_binding_enter(self):
        self.a.db['paths'][2] = str(self.root / 'mednafen.exe')
        self.a.show('Controls')
        self.a.open_keybinds()
        win = self.window()
        target = next(w for w in app.descendants(win) if isinstance(w, app.tk.Button))
        before = target['text']
        target.focus_force()
        self.a.update()
        target.event_generate('<Return>')
        self.a.update()
        self.assertEqual(target['text'], before)
        win.focus_force()
        self.a.update()
        win.event_generate('<z>')
        self.a.update()
        self.assertNotEqual(target['text'], before)

    def test_long_log_is_trimmed(self):
        log = m.DATA / 'beetle/logs/retroarch.log'
        cards.atomic(log, b'[INFO] Creating shader module\n' * 500 + b''.join(b'line %d\n' % i for i in range(2000)))
        self.a.show('Diagnostics')
        text = next(w for w in app.descendants(self.a.inner) if isinstance(w, app.tk.Text)).get('1.0', 'end')
        self.assertIn('line 1999', text)
        self.assertNotIn('line 1000\n', text)


if __name__ == '__main__':
    unittest.main()
