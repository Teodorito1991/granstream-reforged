"""Versioned profiles and routing to the Beetle PSX HW and Mednafen backends."""
from pathlib import Path
import copy
import tempfile
import logging
import cards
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
    'focus_speed': [100, 75, 50, 25],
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
    hd_body=True, hd_eon=True, crisp_sprites=False, focus_speed=100, speed=3, fullscreen=False, stats=False, states=False,
    med_preset='Original', med_shader='none', med_scale=3, med_scanlines=0,
    med_stretch='aspect', med_videoip=0,
    beetle_preset='Faithful', beetle_driver='vulkan', beetle_wide=False,
    **beetle.BEETLE_PRESETS['Faithful'],
    beetle_replace_tex=False, beetle_dump_tex=False, beetle_tex_quality=0,
    beetle_rewind=False, control_scheme='Classic', turbo_attack=False,
    fast_boot=False, analog_dpad=True,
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
        result = beetle.verify(paths, DATA)
        beetle.check_build(result[0], DEFAULT)
        return result
    raise ValueError('Select retroarch.exe (Beetle PSX HW) or the private mednafen.exe.')



def original(p):
    clean = copy.deepcopy(p)
    diff.apply_preset(clean, 'Standard')
    beetle_preset(clean, 'Original')
    med_preset(clean, 'Original')
    clean.update(hd_eon=False, crisp_sprites=False, fast_boot=False, beetle_rewind=False, turbo_attack=False, states=False,
                 beetle_wide=False, beetle_replace_tex=False, beetle_dump_tex=False,
                 beetle_tex_quality=0, stats=False)
    return clean


def resolve(p, backend):
    # Never mutate a saved profile to satisfy a temporary backend or challenge constraint.
    check(p)
    spec = diff.MANIFEST
    if (spec.get('schema') != 1 or spec.get('serial') != 'SLUS-00597'
            or spec.get('track') != launch.DISC or backend not in ('beetle','mednafen')
            or backend not in spec.get('backends', [])):
        raise ValueError('Unsupported backend or disc manifest.')
    out = copy.deepcopy(p)
    notes = []
    if diff.effective_cheats(p):
        notes.append('RAM edits are drafts only. No codes applied.')
    out.update(cap_hp=0, cap_mp=0, cap_def=0, gameplay_mods=[], custom_cheats=[])
    if 'no_ff' in p['challenges']:
        out.update(focus_speed=100, beetle_cpu='100%(native)', beetle_gte_oc=False)
        notes.append('Native timing locked by challenge.')
    if 'no_states' in p['challenges']:
        out.update(states=False, beetle_rewind=False)
        notes.append('State and rewind shortcuts disabled.')
    if backend == 'beetle':
        if out['beetle_driver'] != 'vulkan' and (out['beetle_dump_tex'] or out['beetle_replace_tex']):
            out.update(beetle_dump_tex=False, beetle_replace_tex=False)
            notes.append('HD textures require Vulkan. Texture features paused.')
        if out['beetle_pgxp'] == 'disabled':
            out.update(beetle_pgxp_tex=False, beetle_pgxp_vertex=False)
        if out['beetle_aspect'] != '4:3':
            notes.append('Experimental wide mode stretches menus and HUD.')
        if out['beetle_cpu'] != '100%(native)' or out['beetle_gte_oc']:
            notes.append('Experimental overclock may change game timing.')
        if out['crisp_sprites'] and out['beetle_filter'] != 'nearest':
            notes.append('Experimental sprite filtering exclusion. Sprite textures bypass smoothing.')
    if out['hd_eon'] and backend == 'beetle' and (HOME / 'eon').is_dir():
        if out['beetle_driver'] != 'vulkan' or out['beetle_preset'] == 'Original':
            out['hd_eon'] = False
            notes.append('HD Eon paused. Use Vulkan and a non-Original preset.')
        elif out['beetle_dump_tex'] or out['beetle_replace_tex']:
            out['hd_eon'] = False
            notes.append('HD Eon paused while using texture tools.')
        else:
            out.update(beetle_ssaa=False, beetle_cpu='100%(native)', beetle_gte_oc=False)
            where = 'exploration and battle' if beetle.eon_battle(HOME / 'eon') else 'exploration'
            if out['hd_body'] and beetle.eon_body(HOME / 'eon'):
                both = beetle.body_format(HOME / 'eon' / beetle.EON_BODY) == 3
                where += ', with the HD body in both' if both else ', with the HD body in exploration'
            notes.append(f'HD Eon active in {where}. B switches heads. Native clock, SSAA off.')
    else:
        out['hd_eon'] = False
    if out['focus_speed'] < 100:
        key = 'F7' if backend == 'beetle' else 'the Mednafen slow key'
        notes.append(f"Hold {key} for {out['focus_speed']}% speed.")
    return out, notes


def run(paths, p, rehearsal=None):
    exe, cue, bios, data = verify(paths)
    backend = backend_of(paths)
    settings, notes = resolve(p, backend)
    logging.info('Launch %s rehearsal=%s %s', backend, rehearsal is not None, ' '.join(notes))

    def play(root, practice=False):
        if backend == 'mednafen':
            return mednafen.run(exe, cue, bios, root, settings, cheats_enabled=False,
                                private_home=root / 'home' if practice else None)
        if settings['hd_eon']:
            return beetle.run(exe, cue, bios, root, settings, eon_folder=HOME / 'eon')
        return beetle.run(exe, cue, bios, root, settings)

    if rehearsal is None:
        return play(data)
    if not cards.count(rehearsal):
        raise ValueError('Rehearsal needs an occupied memory card.')
    settings.update(beetle_dump_tex=False, backup_limit=0)
    with launch.locked(data), tempfile.TemporaryDirectory(prefix='practice-', dir=data) as temp:
        root = Path(temp).resolve()
        target = mednafen.card(root) if backend == 'mednafen' else beetle.card(root, cue)
        cards.atomic(target.path, rehearsal)
        return play(root, practice=True)
