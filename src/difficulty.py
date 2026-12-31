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
# Mednafen files cheats under the MD5 of the disc layout (first/last track, lead-out, track LBA and
# control). launch.validate() accepts exactly one disc, so this is a constant.
MED_DISC_MD5 = '320216c88a3e44175273d2cfa1bd9a0d'
_CONDITIONS = {'0': '==', '1': '!=', '2': '<', '3': '>'}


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
        if not item['name'].isprintable():
            raise ValueError('Use a single line for the code name.')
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
        # A named preset promises its exact rules, so stat caps and personal codes switch off too.
        profile.update(cap_hp=0, cap_def=0, cap_mp=0)
        profile['custom_cheats'] = [dict(c, enabled=False) for c in profile.get('custom_cheats', [])]
        if 'no_states' in spec['challenges']:
            profile['states'] = False
        profile['focus_speed'] = 50 if name == 'Story' else 100
        if 'no_ff' in spec['challenges']:
            profile.update(beetle_cpu='100%(native)', beetle_gte_oc=False, beetle_preset='Custom')
    profile['difficulty'] = name


def active_cheats(profile):
    return [c for c in profile.get('custom_cheats', []) if c.get('enabled')]


def cap_code(address, limit):
    """GameShark pair that lowers a 16-bit value only while it is above the limit.

    A bare 80xxxxxx write would refill the stat every frame, turning a cap into invincibility.
    """
    return f'D3{address:06X} {limit:04X}\n80{address:06X} {limit:04X}'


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
        out.append(dict(name=f'Custom Battle HP Cap ({cap_hp})', code=cap_code(0x0C0F04, cap_hp), enabled=True))
    if cap_def > 0:
        out.append(dict(name=f'Custom Defense Cap ({cap_def})', code=cap_code(0x095C98, cap_def), enabled=True))
    if cap_mp > 0:
        out.append(dict(name=f'Custom MP Cap ({cap_mp})', code=cap_code(0x1C981E, cap_mp), enabled=True))
    out.extend(active_cheats(profile))
    return out


def compile_mednafen_lines(entries):
    """Convert enabled GameShark entries into Mednafen (cheat line, condition line) pairs.

    Mednafen reads the line after every cheat as its condition, so both are always needed.
    Supports 30/80 constant writes, each optionally preceded by D0-D3 / E0-E3 conditions.
    Addresses are physical RAM offsets, the form Mednafen itself writes.
    """
    lines = []
    for item in entries:
        if not item.get('enabled'):
            continue
        name = ' '.join(item['name'].split())
        writes, pending = [], []
        for addr_code, val_hex in parse_gameshark(item['code']):
            prefix, addr, value = addr_code[:2], int(addr_code[2:], 16), int(val_hex, 16)
            if prefix[0] in 'DE' and prefix[1] in _CONDITIONS:
                size, digits = (2, 4) if prefix[0] == 'D' else (1, 2)
                value &= 0xFFFF if size == 2 else 0xFF
                pending.append(f'{size} L 0x{addr:08x} {_CONDITIONS[prefix[1]]} 0x{value:0{digits}x}')
            elif prefix in ('30', '80'):
                size = 2 if prefix == '80' else 1
                value &= 0xFFFF if size == 2 else 0xFF
                writes.append((f'R A {size} L 0 {addr:08x} {value:0{size * 2}x}', ', '.join(pending)))
                pending = []
            else:
                raise ValueError(f'Unsupported GameShark code type {prefix} in "{name}". Use 30, 80, D0-D3 or E0-E3.')
        if pending:
            raise ValueError(f'"{name}" ends with a condition but has no code for it to control.')
        for idx, (line, condition) in enumerate(writes, 1):
            suffix = f' ({idx})' if len(writes) > 1 else ''
            lines.append((f'{line} {_MED_TAG} {name}{suffix}', condition))
    return lines


def _split_sections(text):
    """Split psx.cht into loose leading lines and [header, lines] sections."""
    loose, sections = [], []
    for line in text.splitlines():
        if line.startswith('['):
            sections.append([line, []])
        else:
            (sections[-1][1] if sections else loose).append(line)
    return loose, sections


def _user_entries(lines):
    """Return cheat/condition lines from our disc's section that Reforged does not manage."""
    kept, i = [], 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        if _MED_TAG not in lines[i]:
            kept += [lines[i], lines[i + 1] if i + 1 < len(lines) else '']
        i += 2
    return kept


def sync_mednafen_cheats(mednafen_dir, entries):
    """Write or clear Reforged-managed cheats in this disc's section of Mednafen's cheats/psx.cht."""
    cht_path = Path(mednafen_dir) / 'cheats' / 'psx.cht'
    managed = compile_mednafen_lines(entries)
    text = cht_path.read_text(encoding='utf-8', errors='surrogateescape') if cht_path.is_file() else ''
    loose, sections = _split_sections(text)
    # v0.3.0 wrote its lines before any header, where Mednafen ignores them.
    out = [line for line in loose if _MED_TAG not in line]
    ours, others = [], []
    for header, lines in sections:
        if header[1:33].lower() == MED_DISC_MD5:
            ours += _user_entries(lines)
        else:
            others += [header, *lines]
    user_active = any(re.match(r'!?\s*[RCSTA]\s+A\b', line) for line in ours[::2])
    for line, condition in managed:
        ours += [line, condition]
    if ours:
        # No game name: Mednafen would compare it with the CUE filename and skip renamed discs.
        out += [f'[{MED_DISC_MD5}]', *ours]
    out += others
    if out:
        cards.atomic(cht_path, ('\n'.join(out) + '\n').encode('utf-8', errors='surrogateescape'))
    elif cht_path.is_file():
        cht_path.unlink()
    return bool(managed) or user_active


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
