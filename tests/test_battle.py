"""The body on a second figure, as in fights: another skeleton, half the size, polygons of every type. All made up."""
import ctypes as c
import math
import struct
import unittest

from synthetic_rig import COLOUR, FIGHT, FORE, LENGTH, WRIST, fight_quad, fighting, profile, quad
import test_articulated as limb
import synthetic_cloth as made
import test_renderer as base
import rig_import as rig

# by type: command, corners, words with the tag, words from corner to corner, bytes from colour to colour
KINDS = ((0x20, 3, 5, 1, 0), (0x28, 4, 6, 1, 0), (0x30, 3, 7, 2, 8), (0x38, 4, 9, 2, 8),
         (0x24, 3, 8, 2, 0), (0x2C, 4, 10, 2, 0), (0x34, 3, 10, 3, 12), (0x3C, 4, 13, 3, 12))


def stand(shoulder=0, elbow=0, wrist=0, size=.5, at=(-200, 0, limb.DEPTH), axis=2, bend=None):
    """The fighting figure's parts. The game draws it at half size."""
    chest = limb.turn(1, 0)
    upper = limb.times(chest, limb.turn(axis, shoulder))
    fore = limb.times(upper, limb.turn(axis, elbow))
    hand = limb.times(fore, limb.turn(axis, wrist))
    small = lambda m: [[x * size for x in row] for row in m]
    a = limb.move(small(chest), at, (200, 0, 0))
    b = limb.move(small(upper), a, (LENGTH, 0, 0))
    d = limb.move(small(fore), b, (WRIST, 0, 0))
    return [(small(chest), list(at)), (small(upper), a), (small(fore), b), (small(hand), d)]


def second(raw):
    """Where the second rig starts, and each vertex's (parts, weights) there."""
    _, parts, joints, polys, marks, vertices, triangles, *_ = rig.HEADER.unpack_from(raw)
    at = rig.HEADER.size + parts * 52 + joints * 32 + (polys + marks) * 8 + vertices * 56 + triangles * 16
    width, height, *_ = rig.EXTRA.unpack_from(raw, at)
    at += rig.EXTRA.size + vertices * 8 + width * height * 3
    links = [struct.unpack_from('<4B4f', raw, len(raw) - (vertices - i) * 20) for i in range(vertices)]
    places = [struct.unpack_from('<3f', raw, rig.HEADER.size + parts * 52 + joints * 32 + (polys + marks) * 8 + i * 56) for i in range(vertices)]
    return at, [(x[:4], x[4:]) for x in links], places


class Import(unittest.TestCase):
    def setUp(self):
        self.data = fighting()
        self.glb = rig.write_glb(self.data, *rig.mannequin(self.data))

    def test_formats(self):
        for version, want in ((3, b'RMR3'), (2, b'RMR2'), (1, b'RMR1')):
            raw, report = rig.build(self.data, self.glb, version=version)
            self.assertEqual(raw[:4], want)
            self.assertEqual(report['battle'], version == 3)
            self.assertEqual(rig.check(raw).get('battle'), 4 if version == 3 else None)
        # A profile without the second figure, as made before
        self.assertEqual(rig.build(profile(), self.glb)[0], rig.build(self.data, self.glb, version=2)[0])

    def test_hand_takes_its_share(self):
        _, links, places = second(rig.build(self.data, self.glb)[0])
        elbow = 200 + LENGTH
        thick = max(abs(y) for _, y, _ in places) * self.data['units_per_metre']
        for (parts, weights), (x, *_) in zip(links, places):
            self.assertAlmostEqual(sum(weights), 1, 4)
            share = sum(w for p, w in zip(parts, weights) if p == 3)
            along = x * self.data['units_per_metre'] - elbow - WRIST * LENGTH / FORE
            if along < -20 - .6 * max(0, thick - 20):       # thick: the limb's own half width
                self.assertEqual(share, 0)
            if along > 21:
                self.assertGreater(share, .99)
        self.assertTrue(any(0.1 < w < .9 and p == 3 for ps, ws in links for p, w in zip(ps, ws)))

    def test_share_to_the_side(self):
        """A foot takes the toes beside the bone. A hand must leave a wide cuff on the forearm."""
        reach = {}
        for side in (None, 0):
            data = fighting()
            if side is not None:
                data['battle']['parts'][3]['split']['side'] = side
            _, links, places = second(rig.build(data, self.glb)[0])
            wrist = (200 + LENGTH + WRIST * LENGTH / FORE) / data['units_per_metre']
            reach[side] = min(x - wrist for (parts, weights), (x, *_) in zip(links, places) if any(p == 3 and w for p, w in zip(parts, weights)))
        self.assertGreater(reach[0], -.0201)
        self.assertLess(reach[None], reach[0])

    def test_wrong_profiles(self):
        for change in (lambda b: b['parts'][1].update(follows='tail'), lambda b: b['parts'][3].update(on='tail'),
                       lambda b: b['parts'][2].update(stretch=9.), lambda b: b['parts'][1].update(follows='torso'),
                       lambda b: b['joints'][0].update(a='tail'), lambda b: b['parts'][0]['bind'][0].__setitem__(0, 2.)):
            data = fighting()
            change(data['battle'])
            with self.assertRaises(rig.RigError):
                rig.build(data, self.glb)

    def test_damaged(self):
        raw = rig.build(self.data, self.glb)[0]
        for bad in (raw[:-1], raw + b'\0', raw[:second(raw)[0] + 4]):
            with self.assertRaises(rig.RigError):
                rig.check(bad)


class Fight(limb.Limb):
    @staticmethod
    def build(version=3, **changes):
        data = fighting(**changes)
        return rig.build(data, rig.write_glb(data, *rig.mannequin(data)), version=version)[0]

    def work(self, parts, only=None, shape=fight_quad):
        for k in only or range(len(parts)):
            m, t = parts[k]
            r = [round(x * 4096) & 0xffff for row in m for x in row]
            control = (c.c_uint32 * 32)()
            for i in range(4):
                control[i] = r[i * 2] | r[i * 2 + 1] << 16
            control[4] = r[8]
            for i in range(3):
                control[5 + i] = round(t[i]) & 0xffffffff
            control[26] = limb.H
            data = (c.c_uint32 * 6)()
            for i, p in enumerate(shape(k)[:3]):
                data[i * 2], data[i * 2 + 1] = p[0] & 0xffff | (p[1] & 0xffff) << 16, p[2] & 0xffff
            self.lib.rm_gte(control, data, 3)

    def packets(self, parts, only=None, shape=fight_quad):
        return [(shape(k), [tuple(round(x) for x in limb.screen(limb.move(*parts[k], p))) for p in shape(k)]) for k in only or range(len(parts))]

    def drawn(self, parts, **options):
        self.work(parts)
        return [t for _, ts in self.show(self.packets(parts), **options) for t in ts]

    def covered(self, shown, parts):
        joints = [(0, 80, 200), (1, 0, LENGTH), (2, 0, WRIST), (3, 0, FORE - WRIST - 15)]
        for k, a, b in joints:
            for x in range(a, b, 6):
                p = limb.screen(limb.move(*parts[k], (x, 0, 0)))
                self.assertTrue(any(limb.inside(p, t) for t in shown), f'A gap on {FIGHT[k]} at {x}')

    def test_follows_the_figure(self):
        for shoulder, elbow, wrist in ((0, 0, 0), (40, 60, -50), (-60, 130, 40), (20, -120, 60)):
            with self.subTest(shoulder=shoulder, elbow=elbow, wrist=wrist):
                parts = stand(shoulder, elbow, wrist)
                shown = self.drawn(parts)
                self.covered(shown, parts)
                # the shorter forearm ends where this figure's does
                tip = limb.screen(limb.move(*parts[3], (FORE - WRIST, 0, 0)))
                self.assertLess(min(math.dist(tip, v[:2]) for t in shown for v in t), 8)

    def test_hand_keeps_its_grip(self):
        """Whatever the wrist does, the end of the limb is where the game's own hand is. Without the hand, the original stays."""
        for wrist in (0, 45, 108, -108):
            parts = stand(20, 40, wrist)
            shown = self.drawn(parts)
            tip = limb.screen(limb.move(*parts[3], (FORE - WRIST, 0, 0)))
            self.assertLess(min(math.dist(tip, v[:2]) for t in shown for v in t), 8)
            self.covered(shown, parts)
        self.lib.rm_reset()
        self.work(parts, range(3))
        self.assertOriginal(self.show(self.packets(parts, range(3))))

    def test_exploration_is_unchanged(self):
        seen = []
        for version in (2, 3):
            self.rig.write_bytes(self.build(version))
            self.load(base.pack())
            parts = limb.pose(20, 80)
            self.work(parts, shape=quad)
            seen.append(self.show(self.packets(parts, shape=quad)))
        self.assertReplaced(seen[0])
        self.assertEqual(*([(bool(tag), t) for tag, t in x] for x in seen))

    def test_older_files_leave_fights_alone(self):
        for version in (1, 2):
            self.rig.write_bytes(self.build(version))
            self.load(base.pack())
            parts = stand()
            self.work(parts)
            self.assertOriginal(self.show(self.packets(parts)))

    def test_joints_are_measured_at_the_figures_size(self):
        """Ten units at half size are twenty of the figure's own: too far apart."""
        for size, shift, good in ((.5, 5, True), (.5, 10, False), (1., 10, True), (1., 20, False)):
            with self.subTest(size=size, shift=shift):
                self.lib.rm_reset()
                parts = stand(size=size)
                for k in (2, 3):
                    parts[k][1][1] += shift
                self.work(parts)
                shown = self.show(self.packets(parts))
                self.assertReplaced(shown) if good else self.assertOriginal(shown)

    def test_changing(self):
        """Both figures in one picture, as when clothes turn into armour: the original stays."""
        old, new = limb.pose(), stand()
        self.work(old, shape=quad)
        self.work(new)
        self.assertOriginal(self.show(self.packets(old, [0, 1], quad) + self.packets(new, [2, 3])))
        self.assertReplaced(self.show(self.packets(new)))

    def test_count_begun_halfway(self):
        """The first parts to appear are the last of the figure. Later pictures must still be taken whole."""
        self.work(stand(), [2, 3])
        for step in range(12):
            parts = stand(step * 8, step * 9, at=(-200 + step * 12, 0, limb.DEPTH))
            self.work(parts)
            self.assertReplaced(self.show(self.packets(parts)))

    def test_one_picture_only(self):
        """Parts of two pictures do not make a figure, though each fits."""
        a, b = stand(), stand(at=(-120, 60, limb.DEPTH))
        self.work(a)
        self.work(b)
        self.assertOriginal(self.show(self.packets(a, [0, 1]) + self.packets(b, [2, 3])))

    def list_of(self, parts, kind, command=0, shapes=None):
        """Every part as one polygon of this type."""
        code, corners, words, step, tone = KINDS[kind]
        ram, at, tags = c.create_string_buffer(0x10000), base.BASE, []
        for k, (m, t) in enumerate(parts):
            follow = 0x800000 if k == len(parts) - 1 else at + 0x100
            raw = bytearray(words * 4)
            struct.pack_into('<I', raw, 0, words - 1 << 24 | follow)
            for i in range(corners if tone else 1):
                shade = (-30, -10, 10, 30)[i] if corners == 4 else (-20, 0, 20)[i]      # the corners' mean is the colour
                raw[4 + i * tone:7 + i * tone] = bytes(x + (shade if tone else 0) for x in COLOUR)
            raw[7] = code | command
            points = fight_quad(shapes[k] if shapes else k)[:corners]
            for i, p in enumerate(points):
                struct.pack_into('<2h', raw, 8 + i * step * 4, *(round(x) for x in limb.screen(limb.move(m, t, p))))
            raw = bytes(raw) * 2 + b''.join(struct.pack('<3hH', *p, 0) for p in points)
            c.memmove(c.addressof(ram) + at, raw, len(raw))
            tags.append((at, words - 1 << 24 | follow))
            at += 0x100
        self.lib.rm_list_start()
        out = []
        for a, header in tags:
            self.lib.rm_node(ram, 0xffff, a, header)
            out.append(c.c_uint16.in_dll(self.lib, 'rm_node_tag').value)
        return out

    def test_every_polygon_type(self):
        """Armour has shaded and textured polygons, which the exploration clothes do not."""
        from synthetic_rig import fnv
        light = []
        for kind, (_, corners, *_) in enumerate(KINDS):
            with self.subTest(kind):
                data = fighting()
                for k, p in enumerate(data['battle']['parts']):
                    p['polys'] = [[fnv(fight_quad(k)[:corners]), *COLOUR]]
                self.rig.write_bytes(rig.build(data, rig.write_glb(data, *rig.mannequin(data)))[0])
                self.load(base.pack())
                parts = stand(10, 40)
                self.work(parts)
                tags = self.list_of(parts, kind)
                self.assertTrue(all(tags))
                c.c_int.in_dll(self.lib, 'drawn').value = 0
                for tag in tags:
                    self.lib.rm_draw(tag, 0, 0, False, False, False)
                light.append(max((c.c_float * 18 * 20000).in_dll(self.lib, 'all')[0][9:18]))
                self.assertAlmostEqual(light[-1], light[0], 3)
                self.assertFalse(any(self.list_of(parts, kind, command=2)))      # see-through

    def drawn_depths(self):
        """Every triangle drawn: its model, and each corner's distance and how near that counts as."""
        n = c.c_int.in_dll(self.lib, 'drawn').value
        at, near = (c.c_float * 18 * 20000).in_dll(self.lib, 'all'), (c.c_float * 3 * 20000).in_dll(self.lib, 'near_of')
        model = (c.c_uint * 20000).in_dll(self.lib, 'model_of')
        return [(model[i], [(at[i][k * 3 + 2], near[i][k]) for k in range(3)]) for i in range(n)]

    def assertStraight(self, points):
        """Nearness is one straight line in 1/w, from 0 at the back to 1 in front, which is what a depth buffer needs."""
        points = sorted((1 / w, n) for w, n in points)
        a, b = points[0][0], points[-1][0]
        self.assertGreater(b / a, 1.03)
        for x, n in points:
            self.assertAlmostEqual(n, (x - a) / (b - a), 3)

    def test_depth_by_the_pixel(self):
        parts = stand(20, 70, axis=1)
        models = []
        for _ in range(2):
            self.work(parts)
            tags = self.list_of(parts, 1)
            c.c_int.in_dll(self.lib, 'drawn').value = 0
            for tag in tags:
                self.assertTrue(self.lib.rm_draw(tag, 0, 0, False, False, False))
            found = self.drawn_depths()
            self.assertEqual(len({m for m, _ in found}), 1)
            self.assertTrue(found[0][0])
            self.assertStraight([p for _, t in found for p in t])
            self.assertEqual(c.c_uint.in_dll(self.lib, 'near_corners').value, 0)        # nothing left for the game's own
            models.append(found[0][0])
        self.assertNotEqual(*models)

    def held(self, **changes):
        from synthetic_rig import fnv, vert_id
        data = fighting()
        data['battle']['parts'].append(dict(dict(name='shield', held=True, bind=[[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]],
                                                 polys=[[fnv(fight_quad(4)), 0, 0, 0]], verts=[vert_id(p) for p in fight_quad(4)]), **changes))
        self.rig.write_bytes(rig.build(data, rig.write_glb(data, *rig.mannequin(data)))[0])
        self.load(base.pack())
        self.assertTrue(self.on())

    def test_held_is_kept_and_sorted(self):
        """A shield stays the game's own, with its depth among the body's: what is behind it is drawn before it."""
        self.held()
        for away in (-90, 90):
            with self.subTest(away=away):
                parts = stand(10, 40)
                parts.insert(2, (parts[1][0], [parts[1][1][0], parts[1][1][1], parts[1][1][2] + away]))
                order = [0, 1, 4, 2, 3]
                parts = [parts[i] for i in (0, 1, 3, 4, 2)]
                self.work(parts, order)
                tags = self.list_of([parts[i] for i in order], 1, shapes=order)
                self.assertTrue(all(tags))
                count = c.c_int.in_dll(self.lib, 'drawn')
                count.value = 0
                for k, tag in zip(order, tags):
                    replaced = self.lib.rm_draw(tag, 0, 0, False, False, False)
                    self.assertEqual(replaced, k != 4)
                    if k != 4:
                        continue
                    self.assertEqual(c.c_uint.in_dll(self.lib, 'near_corners').value, 4)
                    model, before = c.c_uint.in_dll(self.lib, 'near_model').value, count.value
                    near = list((c.c_float * 4).in_dll(self.lib, 'near_now'))
                    where = [limb.move(*parts[4], p)[2] for p in fight_quad(4)]
                    self.lib.rm_draw(tag, 0, 0, False, False, True)         # the rest of the packet
                    self.assertEqual(count.value, before)
                    self.assertEqual(c.c_uint.in_dll(self.lib, 'near_corners').value, 4)
                    self.lib.rm_drawn()
                    self.assertEqual(c.c_uint.in_dll(self.lib, 'near_corners').value, 0)
                found = self.drawn_depths()
                self.assertTrue(found)
                self.assertEqual({m for m, _ in found}, {model})
                self.assertStraight([p for _, t in found for p in t] + list(zip(where, near)))
                middle = sum(where) / 4
                self.assertTrue(all(sum(w for w, _ in t) / 3 > middle - 1 for _, t in found[:before]))

    def test_held_says_nothing_about_the_figure(self):
        """It may be worked out at any time, or not at all; without the body it is not touched."""
        self.held()
        parts = stand(10, 40)
        shield = (parts[2][0], parts[2][1])
        for order in ((0, 4, 1, 4, 2, 3), (4, 0, 1, 2, 3, 4), (0, 1, 2, 3)):
            with self.subTest(order=order):
                self.lib.rm_reset()
                self.work([*parts, shield], order)
                self.assertReplaced(self.show(self.packets(parts)))
        self.lib.rm_reset()
        self.work([*parts, shield], (0, 1, 4))
        self.assertFalse(any(self.list_of([*parts, shield], 1)))
        # the battle head alone leaves it alone too
        head = self.project(base.BATTLE)
        self.work([*parts, shield], (0, 1, 4))
        shown = self.show([(base.BATTLE, head), *self.packets([*parts, shield], (0, 1, 4))])
        self.assertTrue(shown[0][0] and shown[0][1])
        self.assertOriginal(shown[1:])
        # a shield that is somewhere else than its matrix says is only left alone
        self.work([*parts, shield])
        moved = (shield[0], [shield[1][0] + 60, *shield[1][1:]])
        tags = self.list_of([*parts, moved], 1)
        self.assertTrue(all(tags[:4]))
        self.assertFalse(tags[4])

    def test_layers_keep_their_step(self):
        """A layer comes nearer by so much of the figure's own length, so by half as much at half the size."""
        data = fighting()
        units = data['units_per_metre']

        def sheet(back, colour, layer):
            points = [tuple(x / units for x in (*xy, back)) for xy in ((20, -60), (150, -60), (150, 60), (20, 60))]
            mesh = points, [(0, 0, -1)] * 4, [(0, 0)] * 4, [dict(torso=1.)] * 4, [(0, 2, 1), (0, 3, 2)]
            return mesh, dict(pbrMetallicRoughness=dict(baseColorFactor=[*colour, 1], metallicFactor=0), extras=dict(layer=layer)), 10497
        for size in (.5, 1.):
            for gap, upper in ((.5 * rig.LAYER, True), (1.5 * rig.LAYER, False)):
                with self.subTest(size=size, gap=gap):
                    self.rig.write_bytes(rig.build(data, made.write(data, [sheet(0, (1, 0, 0), 0), sheet(gap, (0, 1, 0), 1)]))[0])
                    self.load(base.pack())
                    shown = self.drawn(stand(size=size))
                    self.assertEqual(len(shown), 4)
                    last = shown[-1][0][3]
                    self.assertEqual(last[1] > last[0], upper)

    def test_head_goes_by_the_body(self):
        """A spell that colours the figure colours the head too, whose own colours are not known."""
        def head(colour):
            parts = stand()
            xy = self.project(base.BATTLE, depth=limb.DEPTH)
            self.work(parts)
            shown = self.show(self.packets(parts) + [(base.BATTLE, xy)], colour=colour)
            self.assertTrue(all(tag for tag, _ in shown))
            return max(max(v[3]) for _, ts in shown for t in ts for v in t), shown
        full, dim = (head(x)[0] for x in (COLOUR, [x // 2 for x in COLOUR]))
        self.assertAlmostEqual(dim / full, .5, delta=.03)

    def test_damaged(self):
        good, parts = self.build(), stand(10, 50)
        at, links, _ = second(good)
        start = len(good) - len(links) * 20
        bad = dict(cut=good[:-1], longer=good + b'\0', short=good[:at + 8])
        for name, where, value in (('no parts', at, 0), ('too many parts', at, 23), ('joints', at + 4, 33), ('polygons', at + 8, 1 << 30), ('no marks', at + 12, 0),
                                   ('flag', at + 16, 2), ('held and replaced', at + 68, None), ('fit', at + 20, 0x7FC00000), ('bind', at + 68, 0x7F800000), ('joint', at + 416, 9),
                                   ('follow', start, 9), ('weight', start + 4, 0x40000000)):
            raw = bytes(48) if value is None else struct.pack('<I', value)
            bad[name] = good[:where] + raw + good[where + len(raw):]
        for name, raw in bad.items():
            with self.subTest(name):
                self.rig.write_bytes(raw)
                self.load(base.pack())
                self.work(parts)
                self.assertOriginal(self.show(self.packets(parts)))
                self.assertTrue(self.draw(base.FIELD, self.project(base.FIELD))[0])
        self.rig.write_bytes(good)
        self.load(base.pack())
        self.work(parts)
        self.assertReplaced(self.show(self.packets(parts)))

    def test_reset(self):
        parts = stand(10, 50)
        self.work(parts)
        self.lib.rm_reset()
        self.assertOriginal(self.show(self.packets(parts)))
        self.work(parts)
        self.assertReplaced(self.show(self.packets(parts)))


if __name__ == '__main__':
    unittest.main()
