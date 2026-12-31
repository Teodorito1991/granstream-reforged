"""Adapter for open-source RetroArch + Beetle PSX HW (mednafen_psx_hw_libretro)."""
from pathlib import Path
import os
import subprocess
import time
import launch
import cards
import mednafen
import difficulty as diff

CORE_NAME = 'mednafen_psx_hw_libretro.dll'
PROGRAM = launch.ROOT / 'retroarch' / 'retroarch.exe'

BEETLE_PRESETS = {
    'Original': dict(
        beetle_scale='1x(native)', beetle_filter='nearest', beetle_dither='1x(native)',
        beetle_msaa='1x', beetle_pgxp='disabled', beetle_pgxp_tex=False,
        beetle_wide=False, beetle_cpu='100%(native)',
    ),
    'Enhanced': dict(
        beetle_scale='4x', beetle_filter='bilinear', beetle_dither='internal resolution',
        beetle_msaa='2x', beetle_pgxp='memory only', beetle_pgxp_tex=True,
        beetle_wide=False, beetle_cpu='100%(native)',
    ),
    'Remastered': dict(
        beetle_scale='8x', beetle_filter='JINC2', beetle_dither='disabled',
        beetle_msaa='4x', beetle_pgxp='memory + CPU', beetle_pgxp_tex=True,
        beetle_wide=False, beetle_cpu='120%',
    ),
    'CRT': dict(
        beetle_scale='2x', beetle_filter='nearest', beetle_dither='1x(native)',
        beetle_msaa='1x', beetle_pgxp='memory only', beetle_pgxp_tex=False,
        beetle_wide=False, beetle_cpu='100%(native)',
    ),
}


def selected(paths):
    return Path(paths[2]).name.lower() == 'retroarch.exe'


def core_path(exe):
    return Path(exe).parent / 'cores' / CORE_NAME


def card(data, cue=None):
    name = (Path(cue).stem + '.srm') if cue else 'Granstream.srm'
    return cards.Card(data, backend='beetle', filename=name)


def verify(paths, data):
    cue, bios, exe = (Path(s).expanduser().resolve(strict=True) for s in paths)
    launch.validate(cue)
    if launch.digest(bios) != mednafen.BIOS:
        raise ValueError('Beetle PSX HW needs your North American SCPH-5501 BIOS.')
    if exe.name.lower() != 'retroarch.exe':
        raise ValueError('Select retroarch.exe for the Beetle PSX HW backend.')
    core = core_path(exe)
    if not core.is_file():
        raise ValueError(f'Missing Beetle PSX HW core: {core}')
    if data.resolve() != data or any(data in f.parents for f in (cue, bios, exe)):
        raise ValueError('Keep game, BIOS, and RetroArch outside the private runtime.')
    return exe, cue, bios, data


def compile_core_options(p):
    driver = p.get('beetle_driver', 'vulkan')
    renderer = 'hardware_vk' if driver == 'vulkan' else 'hardware_gl'
    pgxp = p.get('beetle_pgxp', 'memory only')
    pgxp_tex = 'enabled' if (pgxp != 'disabled' and p.get('beetle_pgxp_tex', True)) else 'disabled'
    wide = 'enabled' if p.get('beetle_wide', False) else 'disabled'
    skip_bios = 'enabled' if p.get('fast_boot', False) else 'disabled'
    opts = {
        'beetle_psx_hw_renderer': renderer,
        'beetle_psx_hw_internal_resolution': p.get('beetle_scale', '4x'),
        'beetle_psx_hw_filter': p.get('beetle_filter', 'bilinear'),
        'beetle_psx_hw_dither_mode': p.get('beetle_dither', 'internal resolution'),
        'beetle_psx_hw_msaa': p.get('beetle_msaa', '2x'),
        'beetle_psx_hw_pgxp_mode': pgxp,
        'beetle_psx_hw_pgxp_texture': pgxp_tex,
        'beetle_psx_hw_pgxp_vertex': 'disabled',
        'beetle_psx_hw_widescreen_hack': wide,
        'beetle_psx_hw_widescreen_hack_aspect_ratio': '16:9',
        'beetle_psx_hw_cpu_freq_scale': p.get('beetle_cpu', '100%(native)'),
        'beetle_psx_hw_skip_bios': skip_bios,
        'beetle_psx_hw_analog_toggle': 'enabled',
        'beetle_psx_hw_shared_memory_cards': 'disabled',
    }
    return '\n'.join(f'{k} = "{v}"' for k, v in opts.items()) + '\n'


def _ra_path(path):
    return str(path).replace('\\', '/')


def compile_config(data, system_dir, save_dir, core_opts_path, cheat_path, p):
    challenges = set(p.get('challenges', []))
    no_ff = 'no_ff' in challenges or 'ironman' in challenges
    no_states = 'no_states' in challenges or 'ironman' in challenges
    speed = 1.0 if no_ff else float(p.get('speed', 3))
    driver = p.get('beetle_driver', 'vulkan')
    aspect_idx = '1' if p.get('beetle_wide', False) else '0'  # 0=4:3, 1=16:9
    analog_dpad = '1' if p.get('analog_dpad', True) else '0'
    lines = [
        f'video_driver = "{driver}"',
        f'video_fullscreen = "{"true" if p.get("fullscreen") else "false"}"',
        f'aspect_ratio_index = "{aspect_idx}"',
        f'fps_show = "{"true" if p.get("stats") else "false"}"',
        f'system_directory = "{_ra_path(system_dir)}"',
        f'savefile_directory = "{_ra_path(save_dir)}"',
        f'savestate_directory = "{_ra_path(data / "beetle" / "states")}"',
        f'screenshot_directory = "{_ra_path(data / "screenshots")}"',
        f'core_options_path = "{_ra_path(core_opts_path)}"',
        f'cheat_database_path = "{_ra_path(cheat_path.parent)}"',
        f'log_dir = "{_ra_path(data / "beetle" / "logs")}"',
        'log_to_file = "true"',
        'log_to_file_timestamp = "false"',
        'frontend_log_level = "1"',
        'libretro_log_level = "1"',
        f'fastforward_ratio = "{speed:.1f}"',
        'apply_cheats_after_load = "true"',
        'savestate_auto_save = "false"',
        'savestate_auto_load = "false"',
        f'input_player1_analog_dpad_mode = "{analog_dpad}"',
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
        'input_exit_emulator = "f12"',
        'input_screenshot = "f10"',
        'input_toggle_fullscreen = "f11"',
        'input_pause_toggle = "f5"',
        f'input_toggle_fast_forward = "{"nul" if no_ff else "f6"}"',
        f'input_hold_fast_forward = "{"nul" if no_ff else "tilde"}"',
        f'input_save_state = "{"nul" if (no_states or not p.get("states")) else "f2"}"',
        f'input_load_state = "{"nul" if (no_states or not p.get("states")) else "f1"}"',
        'config_save_on_exit = "false"',
    ]
    return '\n'.join(lines) + '\n'


def arguments(exe, cue, cfg_path, p):
    args = [exe, '-L', core_path(exe), '--config', cfg_path]
    if p.get('fullscreen'):
        args.append('--fullscreen')
    args.append(cue)
    return args


def run(exe, cue, bios, data, p):
    with launch.locked(data):
        bdir = data / 'beetle'
        sys_dir = bdir / 'system'
        cheats_dir = bdir / 'cheats'
        logs_dir = bdir / 'logs'
        for d in (sys_dir, cheats_dir, logs_dir, bdir / 'states', data / 'screenshots'):
            d.mkdir(parents=True, exist_ok=True)
        # Stage SCPH-5501 BIOS under the exact filename Beetle PSX HW expects
        target_bios = sys_dir / 'scph5501.bin'
        if not target_bios.is_file() or launch.digest(target_bios) != mednafen.BIOS:
            cards.atomic(target_bios, bios.read_bytes())

        slot = card(data, cue)
        slot.prepare()
        slot.backup(limit=p.get('backup_limit', 0))

        core_opts = bdir / 'retroarch-core-options.cfg'
        cards.atomic(core_opts, compile_core_options(p).encode('utf-8'))

        cht_file = cheats_dir / (cue.stem + '.cht')
        active = diff.effective_cheats(p)
        if active:
            cards.atomic(cht_file, diff.compile_retroarch_cht(active).encode('utf-8'))
        elif cht_file.is_file():
            cht_file.unlink()

        cfg_path = bdir / 'retroarch.cfg'
        cards.atomic(cfg_path, compile_config(data, sys_dir, slot.path.parent, core_opts, cht_file, p).encode('utf-8'))

        start = time.monotonic()
        result = subprocess.call(arguments(exe, cue, cfg_path, p), cwd=exe.parent)
        if result:
            raise ValueError('RetroArch / Beetle PSX HW exited with an error. See Diagnostics.')
        cards.read(slot.path)
        return round(time.monotonic() - start)
