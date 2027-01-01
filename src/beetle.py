"""Adapter for open-source RetroArch + Beetle PSX HW (mednafen_psx_hw_libretro)."""
from pathlib import Path
import hashlib
import subprocess
import time
import launch
import cards
import mednafen
import difficulty as diff

CORE_NAME = 'mednafen_psx_hw_libretro.dll'
PROGRAM = launch.ROOT / 'retroarch' / 'retroarch.exe'
# RetroArch names per-core folders after the core's library name.
CORE_LABEL = 'Beetle PSX HW'
# Slang shaders need vulkan or glcore. RetroArch's legacy "gl" driver only accepts GLSL.
VIDEO_DRIVERS = {'vulkan': ('vulkan', 'hardware_vk'), 'gl': ('glcore', 'hardware_gl')}
# enum aspect_ratio in RetroArch 1.20.0 (gfx/video_defines.h). 22 is "core provided".
ASPECT_INDEX = {'4:3': '0', '16:9': '1', '21:9': '4'}

# Every RetroArch hotkey. Stock keys overlap the pad (K pauses, E is slow motion, H resets), and
# RetroArch does not suppress them, so all are cleared and only the documented ones are set again.
HOTKEYS = '''
    enable_hotkey menu_toggle exit_emulator close_content reset toggle_fast_forward hold_fast_forward
    toggle_slowmotion hold_slowmotion rewind pause_toggle frame_advance audio_mute volume_up volume_down
    load_state save_state state_slot_increase state_slot_decrease play_replay record_replay halt_replay
    replay_slot_increase replay_slot_decrease disk_eject_toggle disk_next disk_prev shader_toggle
    shader_next shader_prev cheat_toggle cheat_index_plus cheat_index_minus screenshot recording_toggle
    streaming_toggle grab_mouse_toggle game_focus_toggle toggle_fullscreen desktop_menu_toggle
    toggle_vrr_runloop runahead_toggle preempt_toggle fps_toggle toggle_statistics ai_service
    netplay_ping_toggle netplay_host_toggle netplay_game_watch netplay_player_chat
    netplay_fade_chat_toggle overlay_next osk_toggle send_debug_info
'''.split()

SLANG_SHADERS = {
    'none': (),
    'reforged-cinematic': ('BUILTIN:reforged-cinematic.slangp',),
    'sharpen': ('sharpen/adaptive-sharpen.slangp',),
    'crt-geom': ('crt/crt-geom.slangp',),
    'crt-lottes': ('crt/crt-lottes.slangp',),
    'scalefx': ('edge-smoothing/scalefx/scalefx.slangp', 'scalefx/scalefx.slangp'),
}

# Supersampling resolves the picture back down to native resolution, so HD presets keep it off.
BEETLE_PRESETS = {
    'Original': dict(
        beetle_scale='1x(native)', beetle_filter='nearest', beetle_dither='1x(native)',
        beetle_msaa='1x', beetle_pgxp='disabled', beetle_pgxp_tex=False, beetle_pgxp_vertex=False,
        beetle_aspect='4:3', beetle_cpu='100%(native)', beetle_depth='16bpp(native)',
        beetle_ssaa=False, beetle_gte_oc=False, beetle_cd_precache=False, beetle_shader='none',
    ),
    'Enhanced': dict(
        beetle_scale='4x', beetle_filter='bilinear', beetle_dither='internal resolution',
        beetle_msaa='2x', beetle_pgxp='memory only', beetle_pgxp_tex=True, beetle_pgxp_vertex=False,
        beetle_aspect='4:3', beetle_cpu='100%(native)', beetle_depth='32bpp',
        beetle_ssaa=False, beetle_gte_oc=True, beetle_cd_precache=True, beetle_shader='none',
    ),
    'Remastered': dict(
        beetle_scale='8x', beetle_filter='JINC2', beetle_dither='disabled',
        beetle_msaa='4x', beetle_pgxp='memory + CPU', beetle_pgxp_tex=True, beetle_pgxp_vertex=True,
        beetle_aspect='16:9', beetle_cpu='120%', beetle_depth='32bpp',
        beetle_ssaa=False, beetle_gte_oc=True, beetle_cd_precache=True, beetle_shader='reforged-cinematic',
    ),
    'Ultra 4K': dict(
        beetle_scale='16x', beetle_filter='JINC2', beetle_dither='disabled',
        beetle_msaa='4x', beetle_pgxp='memory + CPU', beetle_pgxp_tex=True, beetle_pgxp_vertex=True,
        beetle_aspect='16:9', beetle_cpu='150%', beetle_depth='32bpp',
        beetle_ssaa=False, beetle_gte_oc=True, beetle_cd_precache=True, beetle_shader='reforged-cinematic',
    ),
    'CRT': dict(
        beetle_scale='2x', beetle_filter='nearest', beetle_dither='1x(native)',
        beetle_msaa='1x', beetle_pgxp='memory only', beetle_pgxp_tex=False, beetle_pgxp_vertex=False,
        beetle_aspect='4:3', beetle_cpu='100%(native)', beetle_depth='16bpp(native)',
        beetle_ssaa=False, beetle_gte_oc=True, beetle_cd_precache=True, beetle_shader='crt-geom',
    ),
}


BEETLE_PRESETS['Faithful'] = dict(BEETLE_PRESETS['Enhanced'], beetle_scale='8x',
                                   beetle_gte_oc=False, beetle_msaa='1x')


def selected(paths):
    return Path(paths[2]).name.lower() == 'retroarch.exe'


def core_path(exe):
    return Path(exe).parent / 'cores' / CORE_NAME


def shader_path(exe, shader_key):
    for rel in SLANG_SHADERS.get(shader_key, ()):
        if rel.startswith('BUILTIN:'):
            candidate = launch.ROOT / 'shaders' / rel.split(':', 1)[1]
        else:
            candidate = Path(exe).parent / 'shaders' / 'shaders_slang' / rel
        if candidate.is_file():
            return candidate
    return None


def textures_dir(cue):
    cue_path = Path(cue)
    return cue_path.parent / f'{cue_path.stem}-texture-replacements'


def card(data, cue=None):
    name = (Path(cue).stem + '.srm') if cue else 'Granstream.srm'
    return cards.Card(data, backend='beetle', filename=name)


def adopt_sorted_card(slot, limit=0):
    """Bring back progress that v0.3.0 sessions saved in a per-core subfolder.

    RetroArch sorted saves into beetlecards/Beetle PSX HW/ while the launcher displayed, backed up
    and imported a different, blank card one level up.
    """
    stray = slot.path.parent / CORE_LABEL / slot.path.name
    if not stray.is_file():
        return False
    try:
        raw = cards.read(stray)
        useful = cards.count(raw) > 0
    except ValueError:
        return False
    if useful:
        if slot.path.exists():
            try:
                current = cards.read(slot.path)
            except ValueError:
                slot.preserve(limit=limit)
            else:
                if cards.count(current) and current != raw:
                    # Do not let an older sorted card replace a live playthrough.
                    cards.atomic(slot._backup_path(), raw)
                    stray.replace(stray.with_name(f'{stray.name}.{time.time_ns()}.adopted'))
                    return False
                slot.preserve(limit=limit)
        cards.atomic(slot.path, raw)
    stray.replace(stray.with_name(f'{stray.name}.{time.time_ns()}.adopted'))
    return useful


def verify(paths, data):
    cue, bios, exe = (Path(s).expanduser().resolve(strict=True) for s in paths)
    launch.validate(cue)
    if bios.stat().st_size != 524288 or launch.digest(bios) not in (mednafen.BIOS, launch.BIOS):
        raise ValueError('Beetle PSX HW needs a verified 512 KiB North American BIOS (SCPH-5501 or ps-22a).')
    if exe.name.lower() != 'retroarch.exe':
        raise ValueError('Select retroarch.exe for the Beetle PSX HW backend.')
    core = core_path(exe)
    if not core.is_file():
        raise ValueError(f'Missing Beetle PSX HW core: {core}')
    if data.resolve() != data or any(data in f.parents for f in (cue, bios, exe)):
        raise ValueError('Keep game, BIOS, and RetroArch outside the private runtime.')
    return exe, cue, bios, data


FRONTEND_SHA256 = '1dc5d6296adafd6ef5ed2b08001f47e647ee63d6323d09c4e50b878966ad84c4'


def check_build(exe, settings):
    # Nightlies rotate. Check advertised option names without executing an unknown core to probe it.
    if launch.digest(exe) != FRONTEND_SHA256:
        raise ValueError('This profile targets the RetroArch 1.20.0 x64 build from Setup. Select it or use Mednafen.')
    image = core_path(exe).read_bytes()
    missing = [line.split()[0] for line in compile_core_options(settings).splitlines()
               if line.split()[0].encode('ascii') not in image]
    if missing:
        raise ValueError('Incompatible Beetle core. Missing ' + ', '.join(missing[:3]) + '. Use Setup or Mednafen.')


def compile_core_options(p):
    renderer = VIDEO_DRIVERS[p.get('beetle_driver', 'vulkan')][1]
    pgxp = p.get('beetle_pgxp', 'memory only')
    pgxp_on = pgxp != 'disabled'
    pgxp_tex = 'enabled' if (pgxp_on and p.get('beetle_pgxp_tex', True)) else 'disabled'
    pgxp_vtx = 'enabled' if (pgxp_on and p.get('beetle_pgxp_vertex', False)) else 'disabled'
    aspect = p.get('beetle_aspect', '16:9' if p.get('beetle_wide', False) else '4:3')
    wide = 'enabled' if aspect in ('16:9', '21:9') else 'disabled'
    wide_ratio = '21:9' if aspect == '21:9' else '16:9'
    skip_bios = 'enabled' if p.get('fast_boot', False) else 'disabled'
    replace_tex = p.get('beetle_replace_tex', False)
    dump_tex = p.get('beetle_dump_tex', False)
    track_tex = replace_tex or dump_tex
    opts = {
        'beetle_psx_hw_renderer': renderer,
        'beetle_psx_hw_internal_resolution': p.get('beetle_scale', '4x'),
        'beetle_psx_hw_depth': p.get('beetle_depth', '32bpp'),
        'beetle_psx_hw_filter': p.get('beetle_filter', 'bilinear'),
        'beetle_psx_hw_filter_exclude_sprite': 'all' if p.get('crisp_sprites') else 'disabled',
        'beetle_psx_hw_dither_mode': p.get('beetle_dither', 'internal resolution'),
        'beetle_psx_hw_msaa': p.get('beetle_msaa', '2x'),
        'beetle_psx_hw_super_sampling': 'enabled' if p.get('beetle_ssaa', False) else 'disabled',
        'beetle_psx_hw_mdec_yuv': 'enabled',
        'beetle_psx_hw_pgxp_mode': pgxp,
        'beetle_psx_hw_pgxp_texture': pgxp_tex,
        'beetle_psx_hw_pgxp_vertex': pgxp_vtx,
        'beetle_psx_hw_widescreen_hint': f'enabled ({wide_ratio})' if wide == 'enabled' else 'disabled',
        'beetle_psx_hw_cpu_freq_scale': p.get('beetle_cpu', '100%(native)').removesuffix('(native)'),
        'beetle_psx_hw_gte_overclock': 'enabled' if p.get('beetle_gte_oc', True) else 'disabled',
        'beetle_psx_hw_cd_access_method': 'precache' if p.get('beetle_cd_precache', True) else 'sync',
        'beetle_psx_hw_skip_bios': skip_bios,
        'beetle_psx_hw_track_textures': 'enabled' if track_tex else 'disabled',
        'beetle_psx_hw_replace_textures': 'enabled' if replace_tex else 'disabled',
        'beetle_psx_hw_dump_textures': 'enabled' if dump_tex else 'disabled',
        # HD Texture Studio reads and writes the classic per-upload folders next to the CUE.
        'beetle_psx_hw_texture_directory': 'content',
        'beetle_psx_hw_hd_dump_mode': 'upload_rect',
        'beetle_psx_hw_hd_replacement_mode': 'upload_rect',
        'beetle_psx_hw_analog_toggle': 'enabled',
        'beetle_psx_hw_shared_memory_cards': 'disabled',
        'beetle_psx_hw_use_mednafen_memcard0_method': 'libretro',
    }
    return '\n'.join(f'{k} = "{v}"' for k, v in opts.items()) + '\n'


def _ra_path(path):
    return str(path).replace('\\', '/')


def compile_config(data, system_dir, save_dir, core_opts_path, cheats_dir, p, shader_file=None):
    challenges = set(p.get('challenges', []))
    no_ff = 'no_ff' in challenges or 'ironman' in challenges
    no_states = 'no_states' in challenges or 'ironman' in challenges
    speed = 1.0 if no_ff else float(p.get('speed', 3))
    driver = VIDEO_DRIVERS[p.get('beetle_driver', 'vulkan')][0]
    aspect = p.get('beetle_aspect', '16:9' if p.get('beetle_wide', False) else '4:3')
    aspect_idx = ASPECT_INDEX.get(aspect, '0')
    states_on = bool(p.get('states')) and not no_states
    hotkeys = dict.fromkeys(HOTKEYS, 'nul')
    hotkeys.update(menu_toggle='f1', exit_emulator='f12', screenshot='f10', toggle_fullscreen='f11', pause_toggle='f5')
    focus = 100 if no_ff else p.get('focus_speed', 100)
    if focus < 100:
        hotkeys['hold_slowmotion'] = 'f7'
    if not no_ff:
        hotkeys.update(toggle_fast_forward='f6', hold_fast_forward='tilde')
    analog_dpad = '1' if p.get('analog_dpad', True) else '0'
    rewind_on = bool(p.get('beetle_rewind', False)) and not no_states
    turbo_on = bool(p.get('turbo_attack', False))
    if rewind_on:
        hotkeys['rewind'] = 'r'
    if states_on:
        # F1 stays with the quick menu.
        hotkeys.update(save_state='f2', load_state='f4')
    modern = p.get('control_scheme', 'Classic') == 'Modern Action'
    if modern:
        pad_lines = [
            'input_player1_up = "w"',
            'input_player1_down = "s"',
            'input_player1_left = "a"',
            'input_player1_right = "d"',
            'input_player1_b = "j"',
            'input_player1_a = "k"',
            'input_player1_y = "u"',
            'input_player1_x = "i"',
            'input_player1_l = "shift"',
            'input_player1_r = "space"',
            'input_player1_l2 = "q"',
            'input_player1_r2 = "e"',
            'input_player1_start = "enter"',
            'input_player1_select = "tab"',
        ]
    else:
        pad_lines = [
            'input_player1_up = "up"',
            'input_player1_down = "down"',
            'input_player1_left = "left"',
            'input_player1_right = "right"',
            'input_player1_b = "k"',
            'input_player1_a = "l"',
            'input_player1_y = "j"',
            'input_player1_x = "i"',
            'input_player1_l = "q"',
            'input_player1_r = "e"',
            'input_player1_l2 = "num1"',
            'input_player1_r2 = "num3"',
            'input_player1_start = "enter"',
            'input_player1_select = "backspace"',
        ]
    lines = [
        'audio_driver = "xaudio"',
        f'video_driver = "{driver}"',
        f'video_fullscreen = "{"true" if p.get("fullscreen") else "false"}"',
        f'aspect_ratio_index = "{aspect_idx}"',
        f'video_shader_enable = "{"true" if shader_file else "false"}"',
        f'fps_show = "{"true" if p.get("stats") else "false"}"',
        f'system_directory = "{_ra_path(system_dir)}"',
        f'savefile_directory = "{_ra_path(save_dir)}"',
        f'savestate_directory = "{_ra_path(system_dir.parent / "states")}"',
        f'screenshot_directory = "{_ra_path(data / "screenshots")}"',
        f'core_options_path = "{_ra_path(core_opts_path)}"',
        f'cheat_database_path = "{_ra_path(cheats_dir)}"',
        # Without this RetroArch reads <config>/Beetle PSX HW/*.opt instead of the file above,
        # so only the first launch would ever apply Graphics changes.
        'global_core_options = "true"',
        'game_specific_options = "false"',
        'auto_overrides_enable = "false"',
        'auto_remaps_enable = "false"',
        'auto_shaders_enable = "false"',
        # Keep the card exactly where the launcher backs it up.
        'sort_savefiles_enable = "false"',
        'sort_savefiles_by_content_enable = "false"',
        'savefiles_in_content_dir = "false"',
        'savestates_in_content_dir = "false"',
        'screenshots_in_content_dir = "false"',
        'sort_screenshots_by_content_enable = "false"',
        # Write memory-card changes during play, not only on a clean exit.
        'autosave_interval = "10"',
        'history_list_enable = "false"',
        'content_runtime_log = "false"',
        'quit_press_twice = "false"',
        f'quick_menu_show_save_load_state = "{"false" if no_states else "true"}"',
        'frontend_log_level = "1"',
        'libretro_log_level = "1"',
        f'fastforward_ratio = "{speed:.1f}"',
        f'slowmotion_ratio = "{100/focus:.6f}"',
        'apply_cheats_after_load = "false"',
        'savestate_auto_save = "false"',
        'savestate_auto_load = "false"',
        f'rewind_enable = "{"true" if rewind_on else "false"}"',
        'rewind_granularity = "2"',
        'rewind_buffer_size = "40"',
        f'input_player1_turbo = "{"t" if turbo_on else "nul"}"',
        # Mode 3: holding the turbo key repeats the default button (B, the PlayStation Cross).
        'input_turbo_mode = "3"',
        'input_turbo_default_button = "0"',
        'input_turbo_period = "6"',
        'input_duty_cycle = "3"',
        f'input_player1_analog_dpad_mode = "{analog_dpad}"',
        *pad_lines,
        *(f'input_{name} = "{key}"' for name, key in hotkeys.items()),
        'config_save_on_exit = "false"',
    ]
    return '\n'.join(lines) + '\n'


def arguments(exe, cue, cfg_path, p, shader_file=None, log_file=None, *, core=None):
    args = [exe, '-L', core or core_path(exe), '--config', cfg_path]
    if log_file:
        # --log-file alone is not enough: nothing is recorded unless verbosity is on.
        args.extend(['--verbose', '--log-file', log_file])
    if shader_file:
        args.extend(['--set-shader', shader_file])
    if p.get('fullscreen'):
        args.append('--fullscreen')
    args.append(cue)
    return args


# Reviewed local builds, newest first: body in battle, textured body, articulated body, battle head, exploration head only.
EON_PACK = {
    CORE_NAME: ('c58b7c71d5c1bba6cab245ddaba25ee4a66601802a03498355bcc30f9c56df1f',
                'e313d8f9a6d9841afdeff3ae6dfd202d87b307c0264bbea11ff0b878d73323fd',
                'ab1c5a2d8de6a61689e29afb8d65b8f72c7dc0bad9acfb6d8ddc11e543e3caad',
                '9e0700d712885f3a28971ac8e7b3860de67ff8bd0b1f3fc51d66d28fa873032d',
                '56718b381d952ddc86d0e24cc7dd0f293ee074922fbde0a6c8fa3e611faafd73'),
    'eon_head.bin': ('d058dcf02f919b7db9bb4af0bd9e997dfe2a2b154ec7677b9291435de9437e87',),
}


def eon_battle(folder):
    path = folder / CORE_NAME
    return path.is_file() and launch.digest(path) in EON_PACK[CORE_NAME][:4]


# The player's own mesh from tools/rig_import.py. It has no fixed hash, and the core checks every field again.
EON_BODY = 'eon_body.rig'


def eon_format(folder):
    """The newest body format the local core reads: 3 has battles and textures, 2 textures, 1 colours. 0: no body."""
    core = folder / CORE_NAME
    digest = launch.digest(core) if core.is_file() else None
    return dict(zip(EON_PACK[CORE_NAME], (3, 2, 1))).get(digest, 0)


def body_format(path):
    with path.open('rb') as file:
        return {b'RMR1': 1, b'RMR2': 2, b'RMR3': 3}.get(file.read(4), 0)


def eon_body(folder):
    path = folder / EON_BODY
    return path.is_file() and eon_format(folder) >= max(1, body_format(path))


def stage_body(folder, bdir, enabled=True):
    target = bdir / 'system' / 'granstream-remaster' / EON_BODY
    if not enabled or not eon_body(folder):
        target.unlink(missing_ok=True)
        return
    path = folder / EON_BODY
    raw = path.read_bytes() if path.stat().st_size <= 16 * 1024 * 1024 else b''
    if raw[:4] not in (b'RMR1', b'RMR2', b'RMR3'):
        raise ValueError(f'Invalid HD body: {EON_BODY}. Rebuild it or remove it.')
    cards.atomic(target, raw)


def stage_eon(folder, bdir, body=True):
    # Validate both inputs before writing either. Never execute scripts from the pack.
    verified = {}
    for name, digests in EON_PACK.items():
        path = folder / name
        if not path.is_file() or path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError(f'Missing or invalid HD Eon file: {name}')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() not in digests:
            raise ValueError(f'Unrecognized HD Eon file: {name}')
        verified[name] = raw
    core = bdir / 'cores' / CORE_NAME
    stage_body(folder, bdir, body)
    cards.atomic(bdir / 'system' / 'granstream-remaster' / 'eon_head.bin', verified['eon_head.bin'])
    cards.atomic(core, verified[CORE_NAME])
    return core


def run(exe, cue, bios, data, p, *, eon_folder=None):
    with launch.locked(data):
        bdir = data / ('beetle-hd' if eon_folder else 'beetle')
        custom = stage_eon(eon_folder, bdir, p.get('hd_body', True)) if eon_folder else None
        sys_dir = bdir / 'system'
        cheats_dir = bdir / 'no-auto-cheats'
        logs_dir = bdir / 'logs'
        for d in (sys_dir, cheats_dir, logs_dir, bdir / 'states', data / 'screenshots'):
            d.mkdir(parents=True, exist_ok=True)
        # Stage verified US BIOS under the exact filename Beetle PSX HW expects
        target_bios = sys_dir / 'scph5501.bin'
        if not target_bios.is_file() or launch.digest(target_bios) != launch.digest(bios):
            cards.atomic(target_bios, bios.read_bytes())

        slot = card(data, cue)
        limit = p.get('backup_limit', 0)
        adopt_sorted_card(slot, limit=limit)
        slot.prepare()
        slot.backup(limit=limit, routine=True)

        core_opts = bdir / 'retroarch-core-options.cfg'
        options = compile_core_options(p)
        if custom:
            options += 'beetle_psx_hw_reforged_models = "enabled"\n'
        cards.atomic(core_opts, options.encode('utf-8'))

        # Old .cht files may belong to the player. Keep them intact and use an empty path.
        shader_file = shader_path(exe, p.get('beetle_shader', 'none'))
        cfg_path = bdir / 'retroarch.cfg'
        cards.atomic(cfg_path, compile_config(data, sys_dir, slot.path.parent, core_opts, cheats_dir, p, shader_file).encode('utf-8'))

        start = time.monotonic()
        result = subprocess.call(arguments(exe, cue, cfg_path, p, shader_file, logs_dir / 'retroarch.log', core=custom), cwd=exe.parent)
        if result:
            raise ValueError('RetroArch / Beetle PSX HW exited with an error. See Diagnostics.')
        cards.read(slot.path)
        return round(time.monotonic() - start)
