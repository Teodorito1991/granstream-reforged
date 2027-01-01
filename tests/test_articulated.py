"""The articulated body, from a GLB through the importer to the triangles drawn. All shapes are made up."""
import ctypes as c
import math
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import rig_import
from synthetic_rig import COLOUR, LENGTH, NAMES, STANCE, profile, quad
import test_renderer as base

H, DEPTH = 1000, 2000


def turn(axis, degrees):
    a = math.radians(degrees)
    s, k = math.sin(a), math.cos(a)
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    m = [[float(x == y) for y in range(3)] for x in range(3)]
    m[i][i], m[i][j], m[j][i], m[j][j] = k, -s, s, k
    return m


def times(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def move(m, t, p):
    return [sum(m[i][k] * p[k] for k in range(3)) + t[i] for i in range(3)]


def pose(shoulder=0, elbow=0, axis=2, camera=None, at=(-350, 0, DEPTH)):
    """Each part's rotation and position in front of the camera."""
    chest = camera or turn(1, 0)
    upper = times(chest, turn(axis, shoulder))
    fore = times(upper, turn(axis, elbow))
    joint = move(chest, at, STANCE[1])
    return [(chest, list(at)), (upper, joint), (fore, move(upper, joint, (LENGTH, 0, 0)))]


def screen(p):
    return p[0] * H / p[2], p[1] * H / p[2]


def inside(p, t):
    d = [(t[(i + 1) % 3][0] - t[i][0]) * (p[1] - t[i][1]) - (t[(i + 1) % 3][1] - t[i][1]) * (p[0] - t[i][0]) for i in range(3)]
    return min(d) >= -1e-6 or max(d) <= 1e-6


class Limb(base.Harness):
    """A three-part limb in front of the renderer."""
    def setUp(self):
        self.rig = self.model.parent / 'eon_body.rig'
        self.addCleanup(self.rig.unlink, missing_ok=True)
        self.rig.write_bytes(self.build())
        self.load(base.pack())

    @staticmethod
    def build(**changes):
        data = profile(**changes)
        return rig_import.build(data, rig_import.write_glb(data, *rig_import.mannequin(data)))[0]

    def work(self, parts, only=range(3)):
        """The console works out each part's points, one part after another."""
        for k in only:
            m, t = parts[k]
            r = [round(x * 4096) & 0xffff for row in m for x in row]
            control = (c.c_uint32 * 32)()
            for i in range(4):
                control[i] = r[i * 2] | r[i * 2 + 1] << 16
            control[4] = r[8]
            for i in range(3):
                control[5 + i] = round(t[i]) & 0xffffffff
            control[26] = H
            data = (c.c_uint32 * 6)()
            for i, p in enumerate(quad(k)[:3]):
                data[i * 2], data[i * 2 + 1] = p[0] & 0xffff | (p[1] & 0xffff) << 16, p[2] & 0xffff
            self.lib.rm_gte(control, data, 3)

    def packets(self, parts, only=range(3)):
        return [(quad(k), [tuple(round(x) for x in screen(move(*parts[k], p))) for p in quad(k)]) for k in only]

    def show(self, packets, command=0x28, colour=COLOUR):
        """Draw one list. Returns, for each packet, its tag and triangles of three (x, y, depth, rgb)."""
        ram, at, where = c.create_string_buffer(0x10000), base.BASE, []
        for n, (points, xy) in enumerate(packets):
            follow = 0x800000 if n == len(packets) - 1 else at + 0x100
            raw = struct.pack('<IBBBB', 5 << 24 | follow, *colour, command) + b''.join(struct.pack('<2h', *p) for p in xy)
            raw = raw * 2 + b''.join(struct.pack('<3hH', *p, 0) for p in points)
            c.memmove(c.addressof(ram) + at, raw, len(raw))
            where.append((at, 5 << 24 | follow))
            at += 0x100
        self.lib.rm_list_start()
        tags = []
        for a, header in where:
            self.lib.rm_node(ram, 0xffff, a, header)
            tags.append(c.c_uint16.in_dll(self.lib, 'rm_node_tag').value)
        count, rows, out = c.c_int.in_dll(self.lib, 'drawn'), (c.c_float * 18 * 20000).in_dll(self.lib, 'all'), []
        for tag in tags:
            count.value = 0
            self.lib.rm_draw(tag, 0, 0, False, False, False)
            out.append((tag, [[(*rows[i][k * 3:k * 3 + 3], rows[i][9 + k * 3:12 + k * 3]) for k in range(3)] for i in range(count.value)]))
        return out

    def drawn(self, parts, **options):
        self.work(parts)
        return [t for _, ts in self.show(self.packets(parts), **options) for t in ts]

    def assertOriginal(self, shown):
        self.assertEqual([(tag, len(t)) for tag, t in shown], [(0, 0)] * len(shown))

    def assertReplaced(self, shown):
        self.assertTrue(all(tag for tag, _ in shown))
        self.assertGreater(sum(len(t) for _, t in shown), 100)


class Articulated(Limb):
    def test_joints_stay_closed(self):
        """Every step along the bones is covered by skin, however the limb bends."""
        for shoulder, elbow in ((0, 0), (40, 0), (0, 60), (-50, 100), (70, -110)):
            with self.subTest(shoulder=shoulder, elbow=elbow):
                parts = pose(shoulder, elbow)
                shown = self.drawn(parts)
                bones = [move(*parts[0], (x, 0, 0)) for x in range(80, 200, 8)]
                bones += [move(*parts[k], (x, 0, 0)) for k in (1, 2) for x in range(0, LENGTH - 20, 8)]
                for p in bones:
                    self.assertTrue(any(inside(screen(p), t) for t in shown), f'A gap at {p}')
                tip = screen(move(*parts[2], (LENGTH, 0, 0)))
                self.assertLess(min(math.dist(tip, v[:2]) for t in shown for v in t), 12)

    def test_rigid_pieces_would_open(self):
        """The same limb without blended weights, to show the check above can fail."""
        data = profile()
        self.rig.write_bytes(rig_import.build(data, rig_import.write_glb(data, *rig_import.mannequin(data, rigid=True)))[0])
        self.load(base.pack())
        longest = lambda ts: max(math.dist(t[i][:2], t[i - 1][:2]) for t in ts for i in range(3))
        rigid = longest(self.drawn(pose(0, 100)))
        self.rig.write_bytes(self.build())
        self.load(base.pack())
        self.assertLess(longest(self.drawn(pose(0, 100))) * 1.5, rigid)

    def test_camera_moves(self):
        for camera, at in ((turn(1, 35), (-200, 50, 1800)), (turn(0, 50), (-350, -80, 2600)), (times(turn(1, -40), turn(2, 90)), (0, -300, 1500))):
            with self.subTest(at=at):
                parts = pose(20, 70, camera=camera, at=at)
                shown = self.drawn(parts)
                self.assertGreater(len(shown), 100)
                for k, x in ((1, 150), (2, 150)):
                    p = move(*parts[k], (x, 0, 0))
                    self.assertTrue(any(inside(screen(p), t) for t in shown))

    def test_depth_order(self):
        """Far to near, and each part of the list comes after what lies behind it."""
        parts = pose(0, 90, axis=1)
        packets = sorted(zip(self.packets(parts), parts), key=lambda x: -sum(move(*x[1], p)[2] for p in x[0][0]))
        self.work(parts)
        shown = self.show([p for p, _ in packets])
        self.assertReplaced(shown)
        depths = [[sum(v[2] for v in t) / 3 for t in ts] for _, ts in shown]
        flat = [d for ds in depths for d in ds]
        self.assertGreater(flat[0] - flat[-1], 200)
        self.assertTrue(all(a >= b - 1 for a, b in zip(flat, flat[1:])))
        for ds, ((points, _), part) in list(zip(depths, packets))[:-1]:
            own = sum(move(*part, p)[2] for p in points) / 4
            self.assertTrue(all(d >= own - 2 for d in ds))

    def test_light_and_tint(self):
        bright = lambda ts: sum(sum(v[3]) for t in ts for v in t) / len(ts)
        level = [bright(self.drawn(pose(camera=turn(0, a), at=(-350, 0, DEPTH)))) for a in (0, 180)]
        normal = self.drawn(pose(0, 50))
        self.assertGreater(len({round(v[3][0], 2) for t in normal for v in t}), 5)
        self.assertTrue(all(0 <= x <= 1 for t in normal for v in t for x in v[3]))
        dark = self.drawn(pose(0, 50), colour=[x // 2 for x in COLOUR])
        self.assertAlmostEqual(bright(dark) / bright(normal), .5, places=2)
        # The light stays with the camera, so the limb is never black from either side.
        self.assertGreater(min(level), .3 * max(level))

    def test_hidden_part(self):
        """Parts behind the camera's view have no packets, but their place is known."""
        parts = pose(10, 50)
        whole = self.drawn(parts)
        self.work(parts)
        shown = self.show(self.packets(parts, (0, 1)))
        self.assertReplaced(shown)
        self.assertEqual(sum(len(t) for _, t in shown), len(whole))

    def test_missing_transform(self):
        parts = pose(10, 50)
        self.work(parts, (0, 1))
        self.assertOriginal(self.show(self.packets(parts, (0, 1))))

    def test_wrong_transform(self):
        parts = pose(10, 50)
        self.work(parts)
        for k in range(3):
            packets = self.packets(parts)
            packets[k] = packets[k][0], [(x + 30, y) for x, y in packets[k][1]]
            self.assertOriginal(self.show(packets))
        self.assertReplaced(self.show(self.packets(parts)))

    def test_parts_apart(self):
        """Each part fits its packets, but the elbow is not where both say."""
        parts = pose(10, 50)
        parts[2] = parts[2][0], [parts[2][1][0], parts[2][1][1] + 60, parts[2][1][2]]
        self.work(parts)
        self.assertOriginal(self.show(self.packets(parts)))

    def test_one_picture(self):
        """The list may be a few pictures old. All parts come from the same one."""
        old, new = pose(0, 20), pose(40, 80, at=(-300, 60, DEPTH))
        first = self.drawn(old)
        for _ in range(2):
            self.work(new)
        again = [t for _, ts in self.show(self.packets(old)) for t in ts]
        self.assertEqual([v[:2] for t in again for v in t], [v[:2] for t in first for v in t])
        mixed = self.packets(old, (0, 1)) + self.packets(new, (2,))
        self.assertOriginal(self.show(mixed))

    def test_far_away(self):
        """From afar neighbouring pictures fit alike. Parts of two must not be mixed."""
        for k in range(12):
            parts = pose(k * 4, k * 9, at=(-350 + k * 25, 0, 20000))
            self.work(parts)
            self.assertReplaced(self.show(self.packets(parts)))

    def test_stale_packet(self):
        """The game can leave one packet of an older picture in the list."""
        parts = pose(10, 50)
        self.work(parts)
        stale = (quad(2), [(x + 200, y) for x, y in self.packets(parts)[2][1]])
        self.assertReplaced(self.show(self.packets(parts) + self.packets(parts, (2,)) * 5 + [stale]))
        self.assertOriginal(self.show(self.packets(parts) + [stale] * 2))

    def test_see_through(self):
        parts = pose(10, 50)
        self.work(parts)
        self.assertOriginal(self.show(self.packets(parts), command=0x2A))

    def test_too_close(self):
        parts = pose(0, 90, axis=1, at=(-350, 0, 310))
        self.work(parts)
        self.assertOriginal(self.show(self.packets(parts)))

    def test_armour_change(self):
        """While the battle figure is in the same list, only its head is new."""
        parts = pose(10, 50)
        self.work(parts)
        battle = (base.BATTLE, self.project(base.BATTLE))
        shown = self.show(self.packets(parts) + [battle])
        self.assertOriginal(shown[:3])
        self.assertEqual(len(shown[3][1]), 1)

    def test_head_and_body(self):
        parts = pose(10, 50)
        self.work(parts)
        head = (base.FIELD, self.project(base.FIELD))
        both = self.show(self.packets(parts) + [head])
        self.assertReplaced(both)
        self.assertEqual(sum(len(t) for _, t in both), len(self.drawn(parts)) + 1)
        # A body that cannot be placed leaves the head alone.
        self.lib.rm_reset()
        self.assertTrue(self.show(self.packets(parts) + [(base.FIELD, self.project(base.FIELD))])[3][0])

    def test_reset_and_toggle(self):
        parts = pose(10, 50)
        self.assertGreater(len(self.drawn(parts)), 100)
        self.lib.rm_reset()
        self.assertOriginal(self.show(self.packets(parts)))
        self.work(parts)
        self.assertReplaced(self.show(self.packets(parts)))
        self.lib.rm_enable(False)
        self.assertFalse(self.on())
        self.lib.rm_enable(True)
        self.work(parts)
        self.assertReplaced(self.show(self.packets(parts)))

    def test_damaged_rig_keeps_the_head(self):
        good, parts = self.build(), pose(10, 50)
        bad = {'empty': b'', 'cut': good[:-1], 'longer': good + b'\0', 'format': b'RMR3' + good[4:]}
        part, joint = 48, 48 + 3 * 52
        vertex = joint + 2 * 32 + 3 * 8 + 12 * 8
        corner = vertex + rig_import.check(good)['vertices'] * 56
        for name, at, value in (('parts', 4, 99), ('triangles', 24, 1 << 30), ('joint', joint, 77), ('corner', corner, 1 << 20),
                                ('bind', part + 4, 0x7FC00000), ('position', vertex, 0x7F800000), ('weight', vertex + 40, 0x40000000),
                                ('link', vertex + 36, 0x63)):
            bad[name] = good[:at] + struct.pack('<I', value) + good[at + 4:]
        for name, raw in bad.items():
            with self.subTest(name):
                self.rig.write_bytes(raw)
                self.load(base.pack())
                self.assertTrue(self.on())
                self.work(parts)
                self.assertOriginal(self.show(self.packets(parts)))
                self.assertTrue(self.draw(base.FIELD, self.project(base.FIELD))[0])
        self.rig.write_bytes(good)
        self.load(base.pack())
        self.assertGreater(len(self.drawn(parts)), 100)


class OldFormat(Articulated):
    """All of the above with an RMR1 file."""
    @staticmethod
    def build(**changes):
        data = profile(**changes)
        return rig_import.build(data, rig_import.write_glb(data, *rig_import.mannequin(data)), legacy=True)[0]


if __name__ == '__main__':
    unittest.main()
