"""Offline Beetle regression probe for an early US crystal save. No RAM write API."""
import argparse
import ctypes as c
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import cards
import launch
import mednafen

CORE = '0f607e1f0c9c83e6e5ba41119b264f50682b80995ff9452383ccd935b722b26a'
FIELDS = dict(projection=0xC0570, lp=0xC0F02, hp=0xC0F04, battle_mp=0xC0F06,
              reserve_candidate=0x1C981E, gp_candidate=0x1C915C, enemy_bar=0xBADF4)


class Game(c.Structure):
    _fields_ = [('path', c.c_char_p), ('data', c.c_void_p), ('size', c.c_size_t), ('meta', c.c_char_p)]


def read_fields(buffer):
    if len(buffer) != 2097152:
        raise ValueError('Expected exactly 2 MiB of guest RAM.')
    return {key: int.from_bytes(buffer[i:i+2], 'little') for key, i in FIELDS.items()}


def probe(core, cue, bios, raw, aspect, private, battle=False):
    """Use libretro API v1 with software rendering. No host input, networking or disk saves."""
    if launch.digest(core) != CORE:
        raise ValueError('Probe requires the exact tested x64 core. See docs/PHASE2.md.')
    launch.validate(cue)
    if launch.digest(bios) != mednafen.BIOS:
        raise ValueError('Expected SCPH-5501.')
    if not cards.list_slots(raw)[0]['used']:
        raise ValueError('Provide a copy with the early B1 crystal save in slot 1.')
    (private / 'scph5501.bin').write_bytes(bios.read_bytes())
    lib = c.CDLL(str(core))
    callbacks = []
    folder = str(private).encode()
    options = {b'beetle_psx_hw_renderer': b'software', b'beetle_psx_hw_skip_bios': b'disabled',
               b'beetle_psx_hw_use_mednafen_memcard0_method': b'libretro',
               b'beetle_psx_hw_widescreen_hint': b'disabled' if aspect == '4:3' else f'enabled ({aspect})'.encode()}

    def bind(name, fn, *signature):
        callback = c.CFUNCTYPE(*signature)(fn)
        callbacks.append(callback)
        getattr(lib, 'retro_set_' + name)(callback)

    def env(cmd, data):
        strings = c.cast(data, c.POINTER(c.c_char_p))
        if cmd in (9, 30, 31):
            strings[0] = folder
            return True
        if cmd == 15:
            value = options.get(strings[0])
            if value:
                strings[1] = value
            return bool(value)
        return cmd in (10, 11, 16, 18, 32, 35)

    pressed = ()
    bind('environment', env, c.c_bool, c.c_uint, c.c_void_p)
    bind('video_refresh', lambda *_: None, None, c.c_void_p, c.c_uint, c.c_uint, c.c_size_t)
    bind('audio_sample', lambda *_: None, None, c.c_short, c.c_short)
    bind('audio_sample_batch', lambda data, n: n, c.c_size_t, c.c_void_p, c.c_size_t)
    bind('input_poll', lambda: None, None)
    bind('input_state', lambda port, device, index, key: int(port == 0 and device == 1 and key in pressed),
         c.c_short, c.c_uint, c.c_uint, c.c_uint, c.c_uint)
    lib.retro_init()
    lib.retro_load_game.restype = c.c_bool
    lib.retro_get_memory_data.restype = c.c_void_p
    lib.retro_get_memory_size.restype = c.c_size_t
    info = Game(str(cue).encode(), None, 0, None)
    loaded = False
    try:
        loaded = lib.retro_load_game(c.byref(info))
        if not loaded:
            raise RuntimeError('Core rejected this disc.')
        ram, slot = (lib.retro_get_memory_data(i) for i in (2, 0))
        if not ram or not slot or lib.retro_get_memory_size(2) != 2097152 or lib.retro_get_memory_size(0) != cards.SIZE:
            raise RuntimeError('Unexpected guest memory layout.')
        # Populate only libretro SAVE_RAM with the player's temporary card copy.
        c.memmove(slot, raw, cards.SIZE)
        lib.retro_set_controller_port_device(0, 1)
        frame = 0

        def play(sequence):
            nonlocal pressed, frame
            for entry in sequence.split():
                length, *pressed = map(int, entry.split(':'))
                for _ in range(length):
                    lib.retro_run()
                    frame += 1
            return read_fields(c.string_at(ram, 2097152))

        route = [
            ('title', '2200 12:3 110 12:3 100 500 14:3 110 14:3 100 14:3 70'),
            ('crystal', '10:0 460 10:0 175 10:0 105 10:0 450'),
            ('status', '10:3 85 8:5 10 8:5 10 8:5 12 10:0 110'),
        ]
        if battle:
            # From the crystal to the first guardian. Cross advances dialogue. All times are core frames.
            route[-1:] = [
                ('guardian', '42:5 10 90:7 35 18:5 89:7 40 16:6 26:4 60:7 30 10:4 60:7 40 95:4 180 135:4 180'),
                ('approach', '10:0 300 ' + '10:0 40 ' * 38),
                ('battle', '10:0 105'),
                ('after_wait', '275'),
                ('after_cast_input', '10:1 200'),
            ]
        for stage, sequence in route:
            values = play(sequence)
            print(json.dumps(dict(stage=stage, frame=frame, **values)))
        if c.string_at(slot, cards.SIZE) != raw:
            raise RuntimeError('Virtual card changed during the sample. No changes were saved.')
    finally:
        if loaded:
            lib.retro_unload_game()
        lib.retro_deinit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('core','cue','bios','card'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--aspect', choices=['4:3','16:9','21:9'], default='4:3')
    parser.add_argument('--battle', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        probe(args.core.resolve(), args.cue.resolve(), args.bios.resolve(), cards.read(args.card),
              args.aspect, Path(temp).resolve(), args.battle)
