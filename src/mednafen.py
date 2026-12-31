"""Adapter for a private Windows Mednafen 1.32.1 installation."""
from pathlib import Path
import os
import re
import subprocess
import time
import launch
import cards

BIOS = '11052b6499e466bbf0a709b1f9cb6834a9418e66680387912451e971cf8a1fef'
EXE = '4ac5560a1f0f23de7e86cb8d3550ad06ec327242f7622852da09cafbf3a15bdf'
PROGRAM = launch.ROOT / 'mednafen' / 'mednafen.exe'

MED_PRESETS = {
    'Original': dict(med_shader='none', med_scale=3, med_scanlines=0, med_stretch='aspect', med_videoip=0),
    'CRT': dict(med_shader='goat', med_scale=3, med_scanlines=25, med_stretch='aspect', med_videoip=0),
    'Sharp': dict(med_shader='autoipsharper', med_scale=4, med_scanlines=0, med_stretch='aspect_int', med_videoip=0),
    'Smooth': dict(med_shader='sabr', med_scale=4, med_scanlines=0, med_stretch='aspect', med_videoip=1),
}

BUTTON_ORDER = [
    ('up', 'D-Pad Up'), ('down', 'D-Pad Down'), ('left', 'D-Pad Left'), ('right', 'D-Pad Right'),
    ('cross', 'Cross (Confirm)'), ('circle', 'Circle (Cancel)'), ('square', 'Square'), ('triangle', 'Triangle'),
    ('l1', 'L1'), ('r1', 'R1'), ('l2', 'L2'), ('r2', 'R2'),
    ('start', 'Start'), ('select', 'Select'),
]

DEFAULT_KEYS = dict(
    start=40, select=42, up=82, down=81, left=80, right=79,
    cross=14, circle=15, square=13, triangle=12, l1=20, r1=8, l2=30, r2=32,
)

MODERN_KEYS = dict(
    start=40, select=43, up=26, down=22, left=4, right=7,
    cross=13, circle=14, square=24, triangle=12, l1=225, r1=44, l2=20, r2=8,
)

# SDL2 scancode -> human-readable label
SDL_SCANCODES = {
    4: 'A', 5: 'B', 6: 'C', 7: 'D', 8: 'E', 9: 'F', 10: 'G', 11: 'H', 12: 'I', 13: 'J',
    14: 'K', 15: 'L', 16: 'M', 17: 'N', 18: 'O', 19: 'P', 20: 'Q', 21: 'R', 22: 'S', 23: 'T',
    24: 'U', 25: 'V', 26: 'W', 27: 'X', 28: 'Y', 29: 'Z',
    30: '1', 31: '2', 32: '3', 33: '4', 34: '5', 35: '6', 36: '7', 37: '8', 38: '9', 39: '0',
    40: 'Enter', 41: 'Escape', 42: 'Backspace', 43: 'Tab', 44: 'Space',
    45: '-', 46: '=', 47: '[', 48: ']', 49: '\\', 51: ';', 52: "'", 54: ',', 55: '.', 56: '/',
    79: 'Right', 80: 'Left', 81: 'Down', 82: 'Up',
    224: 'LCtrl', 225: 'LShift', 226: 'LAlt', 228: 'RCtrl', 229: 'RShift', 230: 'RAlt',
}

# Tkinter keysym (lowercase) -> SDL2 scancode
TK_TO_SDL = {
    **{chr(ord('a') + i): 4 + i for i in range(26)},
    '1': 30, '2': 31, '3': 32, '4': 33, '5': 34, '6': 35, '7': 36, '8': 37, '9': 38, '0': 39,
    'return': 40, 'kp_enter': 40, 'backspace': 42, 'tab': 43, 'space': 44,
    'minus': 45, 'equal': 46, 'bracketleft': 47, 'bracketright': 48, 'backslash': 49,
    'semicolon': 51, 'apostrophe': 52, 'comma': 54, 'period': 55, 'slash': 56,
    'right': 79, 'left': 80, 'down': 81, 'up': 82,
    'control_l': 224, 'shift_l': 225, 'alt_l': 226,
    'control_r': 228, 'shift_r': 229, 'alt_r': 230,
}


def key_label(code):
    return SDL_SCANCODES.get(code, f'Key {code}')


def config_path(exe=None):
    base = Path(exe).parent if exe else PROGRAM.parent
    return base / 'mednafen.cfg'


def read_bindings(cfg=None):
    cfg = Path(cfg) if cfg else config_path()
    bindings = dict(DEFAULT_KEYS)
    if not cfg.is_file():
        return bindings
    text = cfg.read_text(encoding='utf-8', errors='replace')
    for name in DEFAULT_KEYS:
        match = re.search(rf'^psx\.input\.port1\.gamepad\.{name}\s.*?\bkeyboard\s+0x0\s+(\d+)\b', text, flags=re.M)
        if match:
            bindings[name] = int(match.group(1))
    return bindings


def write_bindings(bindings, cfg=None):
    cfg = Path(cfg) if cfg else config_path()
    # The file also stores paths, so keep any non-ASCII or undecodable bytes intact.
    lines = cfg.read_text(encoding='utf-8', errors='surrogateescape').splitlines() if cfg.is_file() else []
    remaining = {k: int(v) for k, v in bindings.items() if k in DEFAULT_KEYS}
    out = []
    for line in lines:
        m = re.match(r'^psx\.input\.port1\.gamepad\.([a-z0-9]+)(?:\s+(.*))?$', line)
        if m and m.group(1) in remaining:
            name = m.group(1)
            # Alternatives are joined by ||. Replace the keyboard one, keep a configured gamepad.
            others = [b.strip() for b in (m.group(2) or '').split('||') if b.strip() and not b.strip().startswith('keyboard')]
            out.append(' || '.join([f'psx.input.port1.gamepad.{name} keyboard 0x0 {remaining.pop(name)}', *others]))
        else:
            out.append(line)
    for name, code in remaining.items():
        out.append(f'psx.input.port1.gamepad.{name} keyboard 0x0 {code}')
    cards.atomic(cfg, ('\n'.join(out) + '\n').encode('utf-8', errors='surrogateescape'))


def selected(paths):
    return Path(paths[2]).name.lower() == 'mednafen.exe'


def verify(paths, data):
    cue, bios, exe = (Path(s).expanduser().resolve(strict=True) for s in paths)
    launch.validate(cue)
    if launch.digest(bios) != BIOS:
        raise ValueError('Mednafen needs your North American SCPH-5501 BIOS.')
    if exe != PROGRAM or launch.digest(exe) != EXE:
        raise ValueError('Use the private Mednafen 1.32.1 from Reforged Setup.')
    if data.resolve() != data or any(data in f.parents for f in (cue, bios)):
        raise ValueError('Keep game files outside the private runtime.')
    return exe, cue, bios, data


def card(data):
    return cards.Card(data, med=True)


# Mednafen's stock save-state keys, by command.
STATE_KEYS = {'save_state': 'keyboard 0x0 62', 'load_state': 'keyboard 0x0 64', 'toggle_state_rewind': 'keyboard 0x0 22+alt'}


def state_arguments(cfg, locked_out):
    """Unbind save-state and rewind keys for crystal-only challenges.

    Mednafen writes command-line settings back to mednafen.cfg, so bindings left blank by an
    earlier challenge are restored. Bindings the player chose are left alone.
    """
    text = cfg.read_text(encoding='utf-8', errors='replace') if cfg.is_file() else ''
    args = []
    for name, default in STATE_KEYS.items():
        if locked_out:
            args += [f'-command.{name}', '']
        elif re.search(rf'^command\.{name}[ \t]*$', text, flags=re.M):
            args += [f'-command.{name}', default]
    return args


def arguments(exe, cue, bios, data, p, cheats_enabled=False):
    scale = str(p.get('med_scale', 3))
    shader = p.get('med_shader', 'none')
    scanlines = int(p.get('med_scanlines', 0))
    stretch = p.get('med_stretch', 'aspect')
    videoip = str(int(p.get('med_videoip', 0)))
    challenges = set(p.get('challenges', []))
    speed = '1' if ('no_ff' in challenges or 'ironman' in challenges) else str(p['speed'])
    focus = 100 if 'no_ff' in challenges else p.get('focus_speed', 100)
    args = [
        exe,
        '-sfspeed', str(focus / 100), '-sftoggle', '0',
        '-psx.bios_na', bios,
        '-filesys.path_sav', card(data).path.parent,
        '-filesys.fname_sav', 'Reforged.%x',
        '-psx.input.port1.memcard', '1',
        '-psx.input.port2.memcard', '0',
        '-filesys.path_snap', data / 'screenshots',
        '-psx.xscale', scale,
        '-psx.yscale', scale,
        '-psx.stretch', stretch,
        '-psx.videoip', videoip,
        '-psx.shader', shader,
        # goat draws its own scanlines. Do not darken the picture twice.
        '-psx.scanlines', '0' if shader == 'goat' else str(scanlines),
        '-video.fs', str(int(p['fullscreen'])),
        '-ffspeed', speed,
        '-cheats', '1' if cheats_enabled else '0',
    ]
    if shader == 'goat':
        args.extend(['-psx.shader.goat.slen', '1' if scanlines > 0 else '0'])
    args.extend(state_arguments(config_path(exe), bool(challenges & {'no_states', 'ironman'})))
    args.append(cue)
    return args


def run(exe, cue, bios, data, p, cheats_enabled=False, private_home=None):
    with launch.locked(data):
        slot = card(data)
        slot.prepare()
        slot.backup(limit=p.get('backup_limit', 0), routine=True)
        (data / 'screenshots').mkdir(exist_ok=True)
        home = private_home or exe.parent
        home.mkdir(parents=True, exist_ok=True)
        cfg = home / 'mednafen.cfg'
        if private_home and config_path(exe).is_file():
            # Keep controller mappings without inheriting paths to real states or cards.
            lines = config_path(exe).read_bytes().splitlines()
            cards.atomic(cfg, b''.join(v + b'\n' for v in lines if v.startswith(b'psx.input.port1.gamepad.')))
        if not cfg.exists():
            write_bindings(DEFAULT_KEYS, cfg)
        start = time.monotonic()
        env = dict(os.environ, MEDNAFEN_HOME=str(home))
        env.pop('HOME', None)
        with (home / 'session.log').open('wb') as output:
            result = subprocess.call(
                arguments(exe, cue, bios, data, p, cheats_enabled=cheats_enabled),
                cwd=home, env=env, stdout=output, stderr=subprocess.STDOUT,
            )
        log = (home / 'session.log').read_text(errors='replace')
        if not log and (home / 'stdout.txt').exists():
            log = (home / 'stdout.txt').read_text(errors='replace')
            (home / 'session.log').write_text(log, encoding='utf-8')
        if result or 'Using module: psx' not in log or 'Initializing video' not in log:
            raise ValueError('Mednafen startup failed. See Diagnostics.')
        cards.read(slot.path)
        return round(time.monotonic() - start)
