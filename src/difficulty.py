"""Difficulty presets, challenge rules, and backend-agnostic GameShark cheat compiler."""
import json
from pathlib import Path
import re
import launch
import cards

MANIFEST = json.loads((launch.ROOT / 'patches/difficulty.json').read_text(encoding='utf-8'))
DIFFICULTY_PRESETS = MANIFEST['presets']
CHALLENGES = MANIFEST['challenges']
MODIFIERS = MANIFEST['modifiers']

_GS_LINE = re.compile(r'^([38DE][0-9A-Fa-f]{7})\s+([0-9A-Fa-f]{4})$')
_MED_TAG = '[Reforged]'


def check_challenges(active):
    if not isinstance(active, list) or not all(isinstance(k, str) for k in active):
        raise ValueError('Invalid challenge list.')
    seen = set(active)
    for key in seen:
        if key not in CHALLENGES:
            raise ValueError('Unknown challenge modifier: ' + key)
        req = set(CHALLENGES[key].get('requires', []))
        if req - seen:
            raise ValueError('Missing prerequisite challenge for ' + CHALLENGES[key]['label'])


def check_modifiers(active, challenges=()):
    if not isinstance(active, list) or not all(isinstance(k, str) for k in active):
        raise ValueError('Invalid gameplay modifier list.')
    seen = set(active)
    all_active = seen | set(challenges)
    for key in seen:
        if key not in MODIFIERS:
            raise ValueError('Unknown gameplay modifier: ' + key)
        conflicts = set(MODIFIERS[key].get('conflicts', []))
        if all_active & conflicts:
            raise ValueError('Incompatible option active for ' + MODIFIERS[key]['label'])
        parse_gameshark(MODIFIERS[key]['code'])


def check_cheats(entries):
    if not isinstance(entries, list):
        raise ValueError('Invalid cheat list.')
    for item in entries:
        if not isinstance(item, dict) or set(item) != {'name', 'code', 'enabled'}:
            raise ValueError('Incomplete cheat entry.')
        if not isinstance(item['name'], str) or not item['name'].strip() or len(item['name']) > 60:
            raise ValueError('Cheat name must be 1–60 characters.')
        if type(item['enabled']) is not bool:
            raise ValueError('Cheat enabled flag must be boolean.')
        parse_gameshark(item['code'])


def parse_gameshark(code_text):
    if not isinstance(code_text, str):
        raise ValueError('Cheat code must be text.')
    pairs = []
    for raw in code_text.replace('+', '\n').splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _GS_LINE.fullmatch(line)
        if not m:
            raise ValueError(f'Invalid PS1 GameShark line: {line}')
        pairs.append((m.group(1).upper(), m.group(2).upper()))
    if not pairs:
        raise ValueError('Enter at least one PS1 GameShark code line (e.g. 8009A5D4 0064).')
    return pairs


def apply_preset(profile, name):
    if name in DIFFICULTY_PRESETS:
        spec = DIFFICULTY_PRESETS[name]
        profile['challenges'] = list(spec['challenges'])
        profile['gameplay_mods'] = list(spec.get('modifiers', []))
        if 'no_states' in spec['challenges']:
            profile['states'] = False
            profile['auto'] = False
    profile['difficulty'] = name


def active_cheats(profile):
    return [c for c in profile.get('custom_cheats', []) if c.get('enabled')]


def effective_cheats(profile):
    """Combine active built-in gameplay modifiers, custom stat caps, and enabled custom cheats."""
    out = []
    for key in profile.get('gameplay_mods', []):
        if key in MODIFIERS:
            spec = MODIFIERS[key]
            out.append(dict(name=spec['label'], code=spec['code'], enabled=True))
    cap_hp = int(profile.get('cap_hp', 0))
    cap_def = int(profile.get('cap_def', 0))
    cap_mp = int(profile.get('cap_mp', 0))
    if cap_hp > 0:
        out.append(dict(name=f'Custom Battle HP Cap ({cap_hp})', code=f'800C0F04 {cap_hp:04X}', enabled=True))
    if cap_def > 0:
        out.append(dict(name=f'Custom Defense Cap ({cap_def})', code=f'80095C98 {cap_def:04X}', enabled=True))
    if cap_mp > 0:
        out.append(dict(name=f'Custom MP Cap ({cap_mp})', code=f'801C981E {cap_mp:04X}', enabled=True))
    out.extend(active_cheats(profile))
    return out


def compile_mednafen_lines(entries):
    """Convert enabled GameShark entries into Mednafen psx.cht lines.

    Supports 8-bit (30xxxxxx 00yy) and 16-bit (80xxxxxx yyyy) constant writes.
    """
    lines = []
    for item in entries:
        if not item.get('enabled'):
            continue
        pairs = parse_gameshark(item['code'])
        name = item['name'].strip().replace('\n', ' ')
        for idx, (addr_code, val_hex) in enumerate(pairs):
            prefix = addr_code[:2]
            if prefix == '30':
                size = 1
                addr = '80' + addr_code[2:]
                val = val_hex[-2:].lstrip('0') or '0'
            elif prefix == '80':
                size = 2
                addr = addr_code
                val = val_hex.lstrip('0') or '0'
            else:
                raise ValueError(
                    f'Mednafen cheat compiler supports 30/80 constant codes; {prefix} conditional codes require Beetle PSX HW.'
                )
            suffix = f' ({idx + 1})' if len(pairs) > 1 else ''
            lines.append(f'R A {size} L 0 {addr.lower()} {val.lower()} {_MED_TAG} {name}{suffix}')
    return lines


def sync_mednafen_cheats(mednafen_dir, entries):
    """Write or clear Reforged-managed cheat lines in Mednafen's cheats/psx.cht."""
    cht_path = Path(mednafen_dir) / 'cheats' / 'psx.cht'
    managed = compile_mednafen_lines(entries)
    existing = []
    if cht_path.is_file():
        existing = [
            line for line in cht_path.read_text(encoding='utf-8', errors='replace').splitlines()
            if _MED_TAG not in line
        ]
    combined = existing + managed
    if combined:
        cards.atomic(cht_path, ('\n'.join(combined) + '\n').encode('utf-8'))
    elif cht_path.is_file():
        cht_path.unlink()
    return bool(managed)


def compile_retroarch_cht(entries):
    """Compile enabled GameShark entries to RetroArch / Beetle PSX HW .cht format."""
    enabled = [c for c in entries if c.get('enabled')]
    out = [f'cheats = {len(enabled)}']
    for i, item in enumerate(enabled):
        pairs = parse_gameshark(item['code'])
        code = '+'.join(f'{a} {v}' for a, v in pairs)
        desc = item['name'].strip().replace('"', "'")
        out.append(f'cheat{i}_desc = "{desc}"')
        out.append(f'cheat{i}_code = "{code}"')
        out.append(f'cheat{i}_enable = true')
    return '\n'.join(out) + '\n'
