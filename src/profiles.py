"""Versioned profiles and DuckStation adapter."""
from pathlib import Path
import copy
import json
import time
import re
import launch
import mednafen
from cards import atomic, Card, count, read

HOME = launch.ROOT / 'local'
DATA = HOME / 'SLUS-00597'
CONFIG = HOME / 'profiles.json'
MANIFEST = json.loads((launch.ROOT/'patches/features.json').read_text(encoding='utf-8'))
FEATURES = MANIFEST['features']
PRESETS = {
    'Original': (1, 'Nearest', 'Unscaled', []),
    'Enhanced': (4, 'BilinearBinAlpha', 'Scaled', ['geometry', 'perspective']),
    'Remastered': (8, 'JINC2BinAlpha', 'TrueColor', ['geometry', 'perspective']),
}
CHOICES = {'scale': [1, 2, 3, 4, 6, 8, 10, 12, 16],
           'filter': ['Nearest','Bilinear','BilinearBinAlpha','JINC2BinAlpha'],
           'color': ['Unscaled','Scaled','TrueColor','TrueColorFull'],
           'speed': [2,3,4,5], 'pad': ['Keyboard + SDL 0','Keyboard + SDL 1','Keyboard only']}
DEFAULT = dict(preset='Original', scale=1, filter='Nearest', color='Unscaled', features=[],
               speed=3, pad=CHOICES['pad'][0], fullscreen=False, stats=False, inputs=False,
               mouse=True, states=False, auto=True)


def preset(p, name):
    if name in PRESETS:
        scale, filtering, color, flags = PRESETS[name]
        p.update(scale=scale, filter=filtering, color=color, features=flags.copy())
    p['preset'] = name


def check(p):
    if not isinstance(p, dict) or set(p) != set(DEFAULT):
        raise ValueError('Incomplete profile.')
    for k, v in DEFAULT.items():
        if type(p[k]) is not type(v) or (k in CHOICES and p[k] not in CHOICES[k]):
            raise ValueError('Invalid setting: ' + k)
    if p['preset'] not in [*PRESETS, 'Custom']:
        raise ValueError('Invalid preset.')
    if not all(isinstance(k,str) for k in p['features']): raise ValueError('Invalid feature list.')
    active = set(p['features'])
    if MANIFEST['schema'] != 1 or MANIFEST['serial'] != 'SLUS-00597' or MANIFEST['sha256'] != launch.DISC:
        raise ValueError('Enhancement manifest does not match this disc.')
    for k in active:
        if k not in FEATURES:
            raise ValueError('Unknown enhancement.')
        f = FEATURES[k]
        if set(f.get('requires', [])) - active or active.intersection(f.get('conflicts', [])):
            raise ValueError('Missing prerequisite or incompatible options for ' + f['label'])


def fresh():
    if mednafen.PROGRAM.is_file():
        return dict(schema=1, paths=['','',str(mednafen.PROGRAM)],active='Default',
                    profiles={'Default':copy.deepcopy(DEFAULT)}, recent=[], seconds=0)
    return dict(schema=1, paths=['', str(launch.APP/'DuckStation/bios/ps-22a.bin'),
                                 str(launch.APP/'Programs/DuckStation'/launch.EXE)],
                active='Default', profiles={'Default':copy.deepcopy(DEFAULT)}, recent=[], seconds=0)


def load(path=CONFIG):
    if not path.exists():
        return fresh()
    db = json.loads(path.read_text(encoding='utf-8-sig'))
    if (not isinstance(db,dict) or db.get('schema') != 1 or not isinstance(db.get('profiles'),dict)
            or not isinstance(db.get('active'),str) or db.get('active') not in db['profiles'] or type(db.get('seconds')) is not int
            or not isinstance(db.get('recent'),list) or not isinstance(db.get('paths'),list)
            or len(db['paths']) != 3 or not all(isinstance(s,str) for s in db['paths']+db['recent'])):
        raise ValueError('Invalid profile database.')
    for p in db['profiles'].values():
        check(p)
    return db


def save(db, path=CONFIG):
    for p in db['profiles'].values():
        check(p)
    atomic(path, json.dumps(db, indent=2).encode())


def compile_ini(p, bios):
    check(p)
    active = p['features']
    ini = launch.settings(bios, p['scale'], '16:9' if 'wide' in active else '4:3',
                          p['pad'] != 'Keyboard only')
    if p['pad'].endswith('1'):
        ini = ini.replace('SDL-0/', 'SDL-1/')
    if not p['mouse']:
        ini = re.sub(r'^Macro.*\n', '', ini, flags=re.M)
    if p['states']:
        ini = ini.replace('[Hotkeys]', '[Hotkeys]\nSaveSelectedSaveState = Keyboard/F2\nLoadSelectedSaveState = Keyboard/F1')
    updates = {'Main.FastForwardSpeed':p['speed'], 'Main.SaveStateOnExit':p['auto'],
               'GPU.DitheringMode':p['color'], 'GPU.TextureFilter':p['filter'],
               'GPU.PGXPTextureCorrection':False, 'Display.ExclusiveFullscreenControl':'Disabled',
               'Display.ShowInputs':p['inputs'], 'Display.ShowSpeed':p['stats'],
               'Display.ShowFPS':p['stats'], 'Display.ShowResolution':p['stats']}
    for k in active:
        updates.update({a:b for a,b in FEATURES[k].items() if '.' in a})
    for key, value in updates.items():
        section, name = key.split('.')
        if not re.fullmatch(r'[A-Za-z0-9/]+',section) or not name.isidentifier() or not re.fullmatch(r'[a-zA-Z0-9_-]+', str(value)):
            raise ValueError('Invalid manifest setting.')
        header = '[' + section + ']'
        line = name + ' = ' + (str(value).lower() if isinstance(value,bool) else str(value))
        if header not in ini:
            ini += '\n'+header+'\n'
        if '\n'+name+' = ' in ini:
            ini = re.sub('^'+name+' = .*$',line,ini,flags=re.M)
        else:
            ini = ini.replace(header,header+'\n'+line)
    return ini


def verify(paths):
    if mednafen.selected(paths):
        return mednafen.verify(paths,DATA)
    exe, cue, bios, data = launch.verify(*(Path(s).expanduser() for s in paths))
    if launch.digest(exe) != '532fa45443a828adae32a08eaeac4dd27e9ad56395d8018ced0d3a71a2b34dd0':
        raise ValueError('Unverified DuckStation build. This candidate targets 0.1-13474 x64.')
    return exe, cue, bios, data


def run(paths, p, resume=False):
    exe,cue,bios,data = verify(paths)
    check(p)
    if mednafen.selected(paths):
        return mednafen.run(exe,cue,bios,data,p)
    if resume and not resumable(p):
        raise ValueError('No resume state. Play and choose Data Load.')
    start = time.monotonic()
    code = launch.play(exe,cue,data,compile_ini(p,bios),p['fullscreen'],resume,'wide' in p['features'])
    elapsed = round(time.monotonic()-start)
    log = (data/'duckstation.log').read_text(errors='replace',encoding='utf-8')
    if code or 'System booted in' not in log or (resume and 'Loading state took' not in log) or str(Card(data).path) not in log or 'SLUS-00597' not in log:
        raise ValueError('Startup incomplete. Review Diagnostics or restore Original.')
    return elapsed

def resumable(p):
    state = DATA/'savestates/SLUS-00597_resume.sav'
    marker = DATA/'resume.info'
    return (p['auto'] and 'wide' not in p['features'] and state.is_file()
            and marker.is_file() and marker.read_bytes() == str(state.stat().st_mtime_ns).encode())
