"""Versioned profiles and routing to the Beetle PSX HW and Mednafen backends."""
from pathlib import Path
import copy
import json
import launch
import mednafen
import beetle
import difficulty as diff
from cards import atomic

HOME = launch.ROOT / 'local'
DATA = HOME / 'SLUS-00597'
CONFIG = HOME / 'profiles.json'
CHOICES = {
    'speed': [2, 3, 4, 5],
    'med_shader': ['none', 'autoipsharper', 'scale2x', 'sabr', 'goat'],
    'med_scale': [2, 3, 4, 5],
    'med_scanlines': [0, 25, 50, 75],
    'med_stretch': ['aspect', 'aspect_int', 'aspect_mult2', 'full'],
    'med_videoip': [0, 1],
    'backup_limit': [0, 5, 10, 15, 25, 50],
    'beetle_driver': ['vulkan', 'gl'],
    'beetle_scale': ['1x(native)', '2x', '4x', '8x', '16x'],
    'beetle_filter': ['nearest', 'bilinear', '3-point', 'SABR', 'xBR', 'JINC2'],
    'beetle_dither': ['1x(native)', 'internal resolution', 'disabled'],
    'beetle_msaa': ['1x', '2x', '4x', '8x'],
    'beetle_pgxp': ['disabled', 'memory only', 'memory + CPU'],
    'beetle_cpu': ['100%(native)', '120%', '150%', '200%'],
    'beetle_aspect': ['4:3', '16:9', '21:9'],
    'beetle_depth': ['16bpp(native)', '32bpp'],
    'beetle_shader': ['none', 'reforged-cinematic', 'sharpen', 'crt-geom', 'crt-lottes', 'scalefx'],
    'control_scheme': ['Classic', 'Modern Action'],
}
DEFAULT = dict(
    speed=3, fullscreen=False, stats=False, states=False,
    med_preset='Original', med_shader='none', med_scale=3, med_scanlines=0,
    med_stretch='aspect', med_videoip=0,
    beetle_preset='Remastered', beetle_driver='vulkan', beetle_scale='8x',
    beetle_filter='JINC2', beetle_dither='disabled',
    beetle_msaa='4x', beetle_pgxp='memory + CPU', beetle_pgxp_tex=True,
    beetle_pgxp_vertex=True, beetle_wide=True, beetle_aspect='16:9',
    beetle_cpu='120%', beetle_depth='32bpp', beetle_ssaa=False,
    beetle_gte_oc=True, beetle_cd_precache=True, beetle_shader='reforged-cinematic',
    beetle_replace_tex=False, beetle_dump_tex=False, beetle_tex_quality=0,
    beetle_rewind=True, control_scheme='Classic', turbo_attack=False,
    fast_boot=True, analog_dpad=True,
    difficulty='Standard', challenges=[], gameplay_mods=[], custom_cheats=[],
    cap_hp=0, cap_def=0, cap_mp=0, guide_done=[],
    backup_limit=15,
)


# Settings of the retired DuckStation backend, still present in profiles up to v0.3.0.
LEGACY_KEYS = {'preset', 'scale', 'filter', 'color', 'features', 'pad', 'inputs', 'mouse', 'auto'}


def migrate_profile(p):
    """Bring profiles from v0.1 to v0.3.0 up to the current schema-1 keys."""
    if not isinstance(p, dict):
        return p
    merged = {k: copy.deepcopy(v) for k, v in p.items() if k not in LEGACY_KEYS}
    for k, v in DEFAULT.items():
        if k not in merged:
            merged[k] = copy.deepcopy(v)
    # Editing a value always switches the preset to Custom, so a named preset follows its definition.
    for key, apply in (('beetle_preset', beetle_preset), ('med_preset', med_preset)):
        if isinstance(merged[key], str):
            apply(merged, merged[key])
    return merged


def med_preset(p, name):
    if name in mednafen.MED_PRESETS:
        p.update(mednafen.MED_PRESETS[name])
    p['med_preset'] = name


def beetle_preset(p, name):
    if name in beetle.BEETLE_PRESETS:
        p.update(beetle.BEETLE_PRESETS[name])
    p['beetle_preset'] = name


def backend_of(paths):
    if mednafen.selected(paths):
        return 'mednafen'
    if beetle.selected(paths):
        return 'beetle'
    return None


def check(p):
    if not isinstance(p, dict) or set(p) != set(DEFAULT):
        raise ValueError('Incomplete profile.')
    for k, v in DEFAULT.items():
        if type(p[k]) is not type(v) or (k in CHOICES and p[k] not in CHOICES[k]):
            raise ValueError('Invalid setting: ' + k)
    if p['med_preset'] not in [*mednafen.MED_PRESETS, 'Custom']:
        raise ValueError('Invalid Mednafen preset.')
    if p['beetle_preset'] not in [*beetle.BEETLE_PRESETS, 'Custom']:
        raise ValueError('Invalid Beetle PSX HW preset.')
    if p['difficulty'] not in [*diff.DIFFICULTY_PRESETS, 'Custom']:
        raise ValueError('Invalid difficulty preset.')
    if not (0 <= p['beetle_tex_quality'] <= 100):
        raise ValueError('Texture quality must be between 0 and 100.')
    if not (0 <= p['cap_hp'] <= 30) or not (0 <= p['cap_def'] <= 255) or not (0 <= p['cap_mp'] <= 999):
        raise ValueError('Custom stat cap out of range.')
    if not all(isinstance(k, str) for k in p['guide_done']):
        raise ValueError('Invalid guide checklist.')
    diff.check_challenges(p['challenges'])
    diff.check_modifiers(p['gameplay_mods'], p['challenges'])
    diff.check_cheats(p['custom_cheats'])


def default_program():
    if beetle.PROGRAM.is_file() or not mednafen.PROGRAM.is_file():
        return str(beetle.PROGRAM)
    return str(mednafen.PROGRAM)


def fresh():
    return dict(schema=1, paths=['', '', default_program()], active='Default',
                profiles={'Default': copy.deepcopy(DEFAULT)}, recent=[], seconds=0)


def load(path=CONFIG):
    if not path.exists():
        return fresh()
    db = json.loads(path.read_text(encoding='utf-8-sig'))
    if (not isinstance(db, dict) or db.get('schema') != 1 or not isinstance(db.get('profiles'), dict)
            or not isinstance(db.get('active'), str) or db.get('active') not in db['profiles']
            or type(db.get('seconds')) is not int
            or not isinstance(db.get('recent'), list) or not isinstance(db.get('paths'), list)
            or len(db['paths']) != 3 or not all(isinstance(s, str) for s in db['paths'] + db['recent'])
            or db['seconds'] < 0):
        raise ValueError('Invalid profile database.')
    for name, p in list(db['profiles'].items()):
        migrated = migrate_profile(p)
        check(migrated)
        db['profiles'][name] = migrated
    if Path(db['paths'][2]).name.lower().startswith('duckstation'):
        db['paths'][2] = default_program()
    return db


def save(db, path=CONFIG):
    for p in db['profiles'].values():
        check(p)
    atomic(path, json.dumps(db, indent=2).encode())


def verify(paths):
    if mednafen.selected(paths):
        return mednafen.verify(paths, DATA)
    if beetle.selected(paths):
        return beetle.verify(paths, DATA)
    raise ValueError('Select retroarch.exe (Beetle PSX HW) or the private mednafen.exe.')


def run(paths, p):
    exe, cue, bios, data = verify(paths)
    check(p)
    if mednafen.selected(paths):
        cheats_on = diff.sync_mednafen_cheats(exe.parent, diff.effective_cheats(p))
        return mednafen.run(exe, cue, bios, data, p, cheats_enabled=cheats_on)
    return beetle.run(exe, cue, bios, data, p)
