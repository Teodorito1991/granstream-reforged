"""Compile the renderer from the public patch and drive it with made-up shapes. No game data. Needs Visual Studio."""
import ctypes as c
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VCVARS = [p for p in (Path(r'C:\Program Files\Microsoft Visual Studio\2022\Community'),
                      Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools'))
          if (p / r'VC\Auxiliary\Build\vcvars64.bat').is_file()]
STUBS = {
    'libretro.h': 'typedef void (*retro_log_printf_t)(int, const char *, ...);\n'
                  'enum { RETRO_LOG_INFO = 1, RETRO_LOG_WARN = 2 };\n',
    'boolean.h': '#include <stdbool.h>\n',
    'mednafen/psx/gte.h': '#include <stdint.h>\nint32_t GTE_ScreenAspect(void);\n',
}
DRIVER = '''
#include <stdint.h>
#include <stdbool.h>
#include "rhi/rhi_intf.h"
#include "libretro.h"
retro_log_printf_t log_cb;
int32_t GTE_ScreenAspect(void) { return 0; }
__declspec(dllexport) int drawn;
__declspec(dllexport) float first_x, first_rgb[3];
void rhi_intf_push_triangle%s
{
   if (!drawn++) { int i; first_x = p0x; for (i = 0; i < 3; i++) first_rgb[i] = precise_rgb[i]; }
}
'''
FIELD = [(-20, -20, 0), (20, -20, 0), (-20, 20, 0), (20, 20, 0)]
BATTLE = [(-31, -20, 1), (20, -21, 2), (-20, 23, 3), (22, 20, 4)]
OFFSET = 5.0
BASE = 0x1000


def fnv(points):
    value = 2166136261 ^ len(points)
    for byte in b''.join(struct.pack('<3h', *p) for p in points):
        value = (value ^ byte) * 16777619 & 0xffffffff
    return value


def vert_id(point):
    x, y, z = (v & 0xffff for v in point)
    return ((z << 32 | y << 16 | x | 1 << 63) * 0x9E3779B97F4A7C15 & 2**64 - 1) >> 32


def pack(skin=(200, 160, 100), corner=2, polys=1):
    """A one-triangle model in the local pack's format, facing the camera."""
    points = [(-10., -10., 0.), (0., 10., 0.), (10., -10., 0.)]
    out = b'RMH1' + struct.pack('<4I', polys, 4, 3, 1) + struct.pack('<I4B', fnv(FIELD), *skin, 7)
    out += b''.join(struct.pack('<4h', *p, 0) for p in FIELD)
    out += b''.join(struct.pack('<6f', *p, .5, .4, .3) for p in points)
    return out + struct.pack('<3If', 0, 1, corner, 0.)


def added(text, name):
    """A file the patch creates."""
    body = text.split(f'+++ b/{name}\n', 1)[1].split('\ndiff --git', 1)[0]
    return '\n'.join(line[1:] for line in body.splitlines()[1:] if line.startswith('+')) + '\n'


@unittest.skipUnless(VCVARS, 'Visual Studio 2022 C++ tools are not installed')
class Renderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(temp.cleanup)
        cls.home = home = Path(temp.name).resolve()
        text = (ROOT / 'renderer' / 'reforged-head.patch').read_text('utf-8')
        source = added(text, 'remaster/remaster.c')
        call = re.search(r'rhi_intf_push_triangle\((.*?)\);', source, re.S).group(1)
        assert call.count(',') == 34, 'The draw call changed: update the stub.'
        floats = ', '.join(f'float p{i}{a}' for i in range(3) for a in 'xyw')
        signature = (f'({floats}, uint32_t c0, uint32_t c1, uint32_t c2, const float *precise_rgb, '
                     + ', '.join(f'uint16_t t{i}' for i in range(14))
                     + ', uint8_t mode, uint8_t shift, bool dither, int blend, bool test, bool set, bool flat, uint32_t uv)')
        table = ('static const float battle_offset[3] = { %ff, 0.0f, 0.0f };\n' % OFFSET
                 + 'static const uint32_t battle_polys[] = { %du };\n' % fnv(BATTLE)
                 + 'static const uint32_t battle_verts[] = { %s };\n' % ', '.join(f'{vert_id(p)}u' for p in BATTLE))
        exports = [n for n in re.findall(r'\b(rm_\w+)\(', added(text, 'remaster/remaster.h'))]
        exports += [f'{n} DATA' for n in ('rm_on', 'rm_node_tag', 'rm_word_tag', 'rm_fifo')]
        files = dict(STUBS, **{'remaster/remaster.c': source, 'remaster/battle_head.h': table,
                               'remaster/remaster.h': added(text, 'remaster/remaster.h'), 'driver.c': DRIVER % signature,
                               'rhi/rhi_intf.h': f'#include <stdint.h>\n#include <stdbool.h>\nvoid rhi_intf_push_triangle{signature};\n'})
        for name, body in files.items():
            (home / name).parent.mkdir(parents=True, exist_ok=True)
            (home / name).write_text(body, 'utf-8')
        (home / 'rm.def').write_text('EXPORTS\n' + '\n'.join(exports) + '\n')
        built = subprocess.run(f'cmd /s /c ""{VCVARS[0]}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul && cl /nologo /std:c17 /W3 /D_CRT_SECURE_NO_WARNINGS '
                               '/LD /I. remaster\\remaster.c driver.c /Fe:rm.dll /link /DEF:rm.def"', cwd=home, capture_output=True, text=True)
        if built.returncode:
            raise AssertionError(built.stdout + built.stderr)
        cls.lib = c.CDLL(str(home / 'rm.dll'))
        kernel = c.WinDLL('kernel32')
        kernel.FreeLibrary.argtypes = [c.c_void_p]
        cls.addClassCleanup(lambda: kernel.FreeLibrary(cls.lib._handle))
        cls.model = home / 'granstream-remaster' / 'eon_head.bin'
        cls.model.parent.mkdir()

    def setUp(self):
        self.load(pack())

    def load(self, raw):
        self.model.write_bytes(raw)
        self.lib.rm_load(str(self.home).encode())
        self.lib.rm_enable(True)

    def on(self):
        return bool(c.c_bool.in_dll(self.lib, 'rm_on').value)

    def project(self, points, depth=1000, shift=0):
        """What the console does: note the matrix, and give the packet's own coordinates."""
        control = (c.c_uint32 * 32)()
        control[0], control[2], control[4] = 4096, 4096, 4096
        control[5], control[7], control[26] = shift & 0xffffffff, depth, 1000
        data = (c.c_uint32 * 6)()
        for i, p in enumerate(points[:3]):
            data[i * 2] = p[0] & 0xffff | (p[1] & 0xffff) << 16
            data[i * 2 + 1] = p[2] & 0xffff
        self.lib.rm_gte(control, data, 3)
        return [(round((p[0] + shift) * 1000 / (p[2] + depth)), round(p[1] * 1000 / (p[2] + depth))) for p in points]

    def draw(self, points, screen, command=0x28, padding=0):
        """One packet through the drawing list. Returns its tag and how many triangles it drew."""
        textured = command & 4
        words = 9 if textured else 5
        packet = struct.pack('<IBBBB', words << 24 | 0x800000, 200, 160, 100, command)
        for x, y in screen:
            packet += struct.pack('<2h', x, y) + (b'\1\2\3\4' if textured else b'')
        ram = c.create_string_buffer(0x4000)
        raw = packet * 2 + b''.join(struct.pack('<3hH', *p, padding) for p in points)
        c.memmove(c.addressof(ram) + BASE, raw, len(raw))
        self.lib.rm_list_start()
        self.lib.rm_node(ram, 0x3fff, BASE, words << 24 | 0x800000)
        tag = c.c_uint16.in_dll(self.lib, 'rm_node_tag').value
        count = c.c_int.in_dll(self.lib, 'drawn')
        count.value = 0
        self.lib.rm_draw(tag, 0, 0, False, False)
        return tag, count.value

    def test_exploration(self):
        tag, count = self.draw(FIELD, self.project(FIELD))
        self.assertTrue(tag)
        self.assertEqual(count, 1)
        self.assertAlmostEqual(c.c_float.in_dll(self.lib, 'first_x').value, -10, places=2)

    def test_battle(self):
        # The game leaves old data after each battle vertex, and textures part of the face.
        for command in (0x28, 0x2C):
            tag, count = self.draw(BATTLE, self.project(BATTLE), command, padding=0x7ABC)
            self.assertTrue(tag)
            self.assertEqual(count, 1)
            self.assertAlmostEqual(c.c_float.in_dll(self.lib, 'first_x').value, -10 + OFFSET, places=2)

    def test_uncertain_alignment(self):
        for points in (FIELD, BATTLE):
            with self.subTest(battle=points is BATTLE):
                self.lib.rm_reset()
                screen = self.project(points)
                self.assertEqual(self.draw(points, [(x + 40, y) for x, y in screen]), (0, 0))
                self.assertTrue(self.draw(points, screen)[0])

    def test_recent_matrix(self):
        # The game may already be working on the next picture.
        screen = self.project(BATTLE)
        for shift in (30, 60, 90):
            self.project(BATTLE, shift=shift)
        self.assertTrue(self.draw(BATTLE, screen)[0])

    def test_see_through(self):
        for points in (FIELD, BATTLE):
            self.assertEqual(self.draw(points, self.project(points), 0x2A), (0, 0))

    def test_unknown_shape(self):
        other = [(x + 1, y, z) for x, y, z in FIELD]
        self.assertEqual(self.draw(other, self.project(FIELD)), (0, 0))

    def test_behind_camera(self):
        self.assertEqual(self.draw(FIELD, self.project(FIELD, depth=8)), (0, 0))

    def test_toggle(self):
        screen = self.project(FIELD)
        self.lib.rm_enable(False)
        self.assertFalse(self.on())
        self.lib.rm_enable(True)
        self.assertTrue(self.draw(FIELD, screen)[0])

    def test_reset_after_state_load(self):
        screen = self.project(BATTLE)
        tags = (c.c_uint16 * 64).in_dll(self.lib, 'rm_fifo')
        tags[3] = 9
        self.lib.rm_reset()
        self.assertEqual(list(tags), [0] * 64)
        self.assertEqual(self.draw(BATTLE, screen), (0, 0))
        self.assertTrue(self.on())
        self.assertTrue(self.draw(BATTLE, self.project(BATTLE))[0])

    def test_skin_matches_original(self):
        self.draw(FIELD, self.project(FIELD))
        rgb = (c.c_float * 3).in_dll(self.lib, 'first_rgb')
        for got, want in zip(rgb, (200, 160, 100)):
            self.assertAlmostEqual(got, want / 255, places=2)

    def test_damaged_models(self):
        good = pack()
        for raw in (b'', good[:50], good[:-1], b'RMH2' + good[4:], pack(corner=3), pack(polys=129)):
            self.load(raw)
            self.assertFalse(self.on())
            self.assertEqual(self.draw(FIELD, self.project(FIELD))[1], 0)
        self.load(good)
        self.assertTrue(self.on())

    def test_repeated_loads(self):
        for _ in range(20):
            self.load(pack())
        self.assertTrue(self.draw(BATTLE, self.project(BATTLE))[0])
        self.lib.rm_unload()
        self.assertFalse(self.on())


if __name__ == '__main__':
    unittest.main()
