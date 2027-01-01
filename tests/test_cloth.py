"""Textures, shine, layers and round joints: the importer and the renderer together. All shapes and pictures are made up."""
import ctypes as c
import io
import math
import struct
import unittest

from synthetic_rig import profile
import synthetic_cloth as made
import rig_import as rig
import test_articulated as limb
import test_renderer as base
from test_rig_import import repack, skin

try:
    from PIL import Image
except ImportError:
    Image = None
CHAIN = ('torso', 'upper_arm_l', 'forearm_l')


def extra(raw):
    """Where the second part of an RMR2 file starts, and what it holds."""
    _, parts, joints, polys, marks, vertices, triangles, *_ = rig.HEADER.unpack_from(raw)
    at = rig.HEADER.size + parts * 52 + joints * 32 + (polys + marks) * 8 + vertices * 56 + triangles * 16
    width, height, roundness, _ = rig.EXTRA.unpack_from(raw, at)
    rows = [struct.unpack_from('<2H4B', raw, at + 16 + i * 8) for i in range(vertices)]
    return at, width, height, rows, raw[at + 16 + vertices * 8:]


def one(picture, uvs=None, wrap=10497, material=None, repeat=(2, 4)):
    """One sleeve with one material."""
    data = profile()
    mesh = made.grid(data, CHAIN, repeat=repeat)
    if uvs:
        mesh = (*mesh[:2], [uvs(*uv) for uv in mesh[2]], *mesh[3:])
    material = dict(name='cloth', picture=picture, pbrMetallicRoughness=dict(metallicFactor=0), **(material or {}))
    return data, mesh, made.write(data, [(mesh, material, wrap)])


def gradient(w=32, h=48):
    """Every texel is different, and neighbours are close."""
    picture = Image.new('RGB', (w, h))
    picture.putdata([(40 + x * 5, 30 + y * 4, 90) for y in range(h) for x in range(w)])
    return picture


@unittest.skipUnless(Image, 'Pillow is not installed')
class Atlas(unittest.TestCase):
    def look(self, raw, i, width=None):
        """The texel at a vertex, blended as the graphics card does."""
        _, w, h, rows, texels = extra(raw)
        x, y = rows[i][0] / 32767 * w - .5, rows[i][1] / 32767 * h - .5
        out = [0., 0., 0.]
        for a, p in ((math.floor(x), 1 - x % 1), (math.floor(x) + 1, x % 1)):
            for b, q in ((math.floor(y), 1 - y % 1), (math.floor(y) + 1, y % 1)):
                at = (b * w + a) * 3
                out = [o + p * q * t for o, t in zip(out, texels[at:at + 3])]
        return out

    def expect(self, picture, u, v, wrap):
        w, h = picture.size
        turn = {10497: lambda i, n: i % n, 33071: lambda i, n: min(max(i, 0), n - 1),
                33648: lambda i, n: i % n if i // n % 2 == 0 else n - 1 - i % n}[wrap]
        x, y, out = u * w - .5, v * h - .5, [0., 0., 0.]
        for a, p in ((math.floor(x), 1 - x % 1), (math.floor(x) + 1, x % 1)):
            for b, q in ((math.floor(y), 1 - y % 1), (math.floor(y) + 1, y % 1)):
                out = [o + p * q * t for o, t in zip(out, picture.getpixel((turn(a, w), turn(b, h))))]
        return out

    def same(self, raw, picture, uvs, wrap, off=1.5):
        for i in range(0, len(uvs), 7):
            for a, b in zip(self.look(raw, i), self.expect(picture, *uvs[i], wrap)):
                self.assertAlmostEqual(a, b, delta=off)

    def test_repeating(self):
        """The same picture as the GLB shows, whichever way it repeats."""
        picture = gradient()
        for wrap in (10497, 33648, 33071):
            with self.subTest(wrap):
                data, mesh, glb = one(picture, lambda u, v: (u - .6, v * .7 - .8), wrap)
                raw, report = rig.build(data, glb)
                self.assertEqual(report['notes'], [])
                self.same(raw, picture, mesh[2], wrap)

    def test_mapping_node(self):
        picture, turn = gradient(), dict(offset=[.25, -.1], scale=[.5, 2.], rotation=.4)
        material = dict(pbrMetallicRoughness=dict(metallicFactor=0, baseColorTexture=dict(extensions=dict(KHR_texture_transform=turn))))
        data = profile()
        mesh = made.grid(data, CHAIN, repeat=(1, 1))
        raw, _ = rig.build(data, made.write(data, [(mesh, dict(material, picture=picture), 10497)]))
        k, n = math.cos(.4), math.sin(.4)
        uvs = [(k * .5 * u + n * 2 * v + .25, -n * .5 * u + k * 2 * v - .1) for u, v in mesh[2]]
        self.same(raw, picture, uvs, 10497)

    def test_far_islands_cost_nothing(self):
        data, _, near = one(gradient(), repeat=(1, 1))
        _, _, far = one(gradient(), lambda u, v: (u + 7, v - 12), repeat=(1, 1))
        a, b = rig.build(data, near)[0], rig.build(data, far)[0]
        self.assertEqual(extra(a)[1:3], extra(b)[1:3])
        for x, y in zip(extra(a)[3], extra(b)[3]):
            self.assertLessEqual(max(abs(p - q) for p, q in zip(x, y)), 1)

    def test_neighbours_stay_apart(self):
        """A red and a green cloth share the texture. No level may mix them at a vertex."""
        data = profile()
        parts = [(made.grid(data, CHAIN, *span, repeat=(1, 1)), dict(picture=Image.new('RGB', (40, 24), colour),
                  pbrMetallicRoughness=dict(metallicFactor=0)), 10497) for span, colour in (((0, .5), (250, 0, 0)), ((.5, 1), (0, 250, 0)))]
        raw, _ = rig.build(data, made.write(data, parts))
        _, w, h, rows, texels = extra(raw)
        level = Image.frombytes('RGB', (w, h), texels)
        for n in range(5):
            small = level if not n else level.reduce(2 ** n)
            for i, row in enumerate(rows):
                x, y = (min(int(r / 32767 * s), s - 1) for r, s in zip(row, small.size))
                want = (250, 0, 0) if i < len(parts[0][0][0]) else (0, 250, 0)
                self.assertEqual(small.getpixel((x, y)), want)

    def test_too_large(self):
        data, mesh, glb = one(made.cloth(256), repeat=(3, 3))
        raw, report = rig.build(data, glb, atlas=256)
        self.assertEqual(report['texture'], '256 by 256')
        self.assertIn('reduced to', ' '.join(report['notes']))
        self.assertEqual(rig.check(raw)['texture'], (256, 256))
        with self.assertRaisesRegex(rig.RigError, 'repeat'):
            rig.build(data, one(made.cloth(256), lambda u, v: (u * 5000, v))[2])

    def test_occlusion(self):
        data = profile()
        mesh = made.grid(data, CHAIN)
        glb = made.write(data, [(mesh, dict(picture=Image.new('RGB', (16, 16), (200, 100, 50)), pbrMetallicRoughness=dict(metallicFactor=0)), 10497)])
        doc, blob = rig.read_glb(glb)
        shade = io_png(Image.new('RGB', (8, 8), (64, 0, 0)))
        doc['bufferViews'].append(dict(buffer=0, byteOffset=len(blob), byteLength=len(shade)))
        doc['images'].append(dict(bufferView=len(doc['bufferViews']) - 1, mimeType='image/png'))
        doc['textures'].append(dict(source=1))
        doc['materials'][0]['occlusionTexture'] = dict(index=1, strength=.5)
        raw, _ = rig.build(data, repack(doc, blob + shade))
        k = rig.to_srgb(1 + .5 * (64 / 255 - 1))
        for a, b in zip(self.look(raw, 0), (200, 100, 50)):
            self.assertAlmostEqual(a, b * k, delta=1.5)

    def test_shine(self):
        data = profile()
        mesh = made.grid(data, CHAIN)
        for metal, want in ((dict(metallicFactor=1, roughnessFactor=.2), 204), (dict(metallicFactor=0, roughnessFactor=.2), 0), ({}, 0)):
            raw, _ = rig.build(data, made.write(data, [(mesh, dict(pbrMetallicRoughness=metal), 10497)]))
            self.assertEqual({r[5] for r in extra(raw)[3]}, {want})

    def test_touching_points_share_weights(self):
        """Two pieces of a sleeve that meet at a ring, weighted differently there."""
        data = profile()
        upper, lower = made.grid(data, CHAIN, 0, .5), made.grid(data, CHAIN, .5, 1)
        for w in lower[3][:made.AROUND + 1]:
            w.update(torso=.5)
        blank = dict(pbrMetallicRoughness=dict(metallicFactor=0))
        raw, report = rig.build(data, made.write(data, [(upper, blank, 10497), (lower, blank, 10497)]))
        self.assertIn('touch', ' '.join(report['notes']))
        places = {}
        for v in skin(raw):
            places.setdefault(tuple(round(x, 4) for x in v[0]), []).append(v[3])
        self.assertTrue(any(len(v) > 1 for v in places.values()))
        self.assertTrue(all(w == v[0] for v in places.values() for w in v))

    def test_damaged_picture(self):
        data, _, glb = one(gradient())
        at = glb.index(b'\x89PNG')
        with self.assertRaises(rig.RigError):
            rig.build(data, glb[:at] + b'nope' + glb[at + 4:])

    def test_same_file_every_time(self):
        data = profile()
        self.assertEqual(rig.build(data, made.clothed(data))[0], rig.build(data, made.clothed(data))[0])


def depth(p, t):
    """How far a triangle is at a point of the screen."""
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = t
    area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) or 1e-9
    v = ((p[0] - ax) * (cy - ay) - (p[1] - ay) * (cx - ax)) / area
    w = ((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) / area
    return 1 / ((1 - v - w) / az + v / bz + w / cz)


def io_png(picture):
    out = io.BytesIO()
    picture.save(out, 'PNG')
    raw = out.getvalue()
    return raw + b'\0' * (-len(raw) % 4)


@unittest.skipUnless(Image, 'Pillow is not installed')
class Cloth(limb.Limb):
    def setUp(self):
        super().setUp()
        self.able(True)

    @staticmethod
    def build(**options):
        data = profile()
        return rig.build(data, made.clothed(data), **options)[0]

    def use(self, raw):
        self.rig.write_bytes(raw)
        self.load(base.pack())

    def able(self, yes):
        c.c_int.in_dll(self.lib, 'can_texture').value = yes

    def paint(self, parts, **options):
        """All triangles in the order drawn: (corners of x, y, depth; light; uv or None)."""
        self.work(parts)
        seen, count = c.c_int.in_dll(self.lib, 'textured'), c.c_int.in_dll(self.lib, 'drawn')
        seen.value = 0
        plain = [t for _, ts in self.show(self.packets(parts), **options) for t in ts]
        rows = (c.c_float * 24 * 20000).in_dll(self.lib, 'cloth')
        cloth = [list(rows[i]) for i in range(seen.value)]
        count.value = 0
        return [([tuple(r[k * 3:k * 3 + 3]) for k in range(3)], [r[9 + k * 3:12 + k * 3] for k in range(3)],
                 [tuple(r[18 + k * 2:20 + k * 2]) for k in range(3)]) for r in cloth], plain

    def test_texture_reaches_the_renderer(self):
        cloth, plain = self.paint(limb.pose(10, 50))
        self.assertGreater(len(cloth), 200)
        self.assertGreater(len(plain), 10)              # the copper bands have no picture
        raw = self.build()
        known = {r[:2] for r in extra(raw)[3]}
        self.assertTrue(all(uv in known for _, _, uvs in cloth for uv in uvs))
        self.assertTrue(all(len(set(uvs)) == 3 for _, _, uvs in cloth))
        self.assertTrue(all(0 <= x < 2 for _, light, _ in cloth for v in light for x in v))

    def test_levels(self):
        self.paint(limb.pose())
        raw = self.build()
        _, w, h, _, texels = extra(raw)
        serial, width, height, levels, *_ = struct.unpack_from('<4I', bytes((c.c_char * 16).in_dll(self.lib, 'shown')))
        where = (c.c_void_p * 7).in_dll(self.lib, 'shown')
        self.assertEqual((width, height, levels), (w, h, 5))
        picture = Image.frombytes('RGB', (w, h), texels)
        for n in range(5):
            size = (w >> n) * (h >> n)
            level = c.string_at(where[2 + n], size * 4)
            self.assertEqual(set(level[3::4]), {0})
            want = picture.reduce(2 ** n).tobytes() if n else texels
            for i in range(0, size, 97):
                self.assertGreater(max(level[i * 4:i * 4 + 3]), 0)
                for a, b in zip(level[i * 4:i * 4 + 3], want[i * 3:i * 3 + 3]):
                    self.assertLessEqual(abs(a - b), 2)
        self.use(raw)
        self.paint(limb.pose())
        self.assertNotEqual(serial, c.c_uint32.in_dll(self.lib, 'shown').value)

    def test_black_is_not_a_hole(self):
        data, _, glb = one(Image.new('RGB', (16, 16)))
        self.use(rig.build(data, glb)[0])
        self.paint(limb.pose())
        level = c.string_at((c.c_void_p * 7).in_dll(self.lib, 'shown')[2], 64)
        self.assertEqual(level, b'\1\1\1\0' * 16)

    def test_renderer_without_textures(self):
        """OpenGL gets the same triangles in the vertices' own colours."""
        parts = limb.pose(10, 50)
        cloth, plain = self.paint(parts)
        self.able(False)
        none, all_plain = self.paint(parts)
        self.assertEqual(len(none), 0)
        self.assertEqual(len(all_plain), len(cloth) + len(plain))
        tone = [sum(v[3][k] for t in all_plain for v in t) / len(all_plain) / 3 for k in range(3)]
        self.assertGreater(tone[2], tone[0])            # teal, not grey

    def test_tint(self):
        light = lambda ts: sum(sum(v) for _, l, _ in ts for v in l) / len(ts)
        parts = limb.pose(0, 40)
        full = light(self.paint(parts)[0])
        half = light(self.paint(parts, colour=[x // 2 for x in limb.COLOUR])[0])
        self.assertAlmostEqual(half / full, .5, delta=.02)

    def test_coat_covers_shirt(self):
        """Layers a few millimetres apart keep their order, however the limb bends."""
        data, tops = profile(), {}
        under, coat = (Image.new('RGB', (16, 16), x) for x in ((250, 0, 0), (0, 250, 0)))
        for layer in (0, 1):
            pieces = [(made.grid(data, CHAIN), dict(picture=under, pbrMetallicRoughness=dict(metallicFactor=0)), 10497),
                      (made.grid(data, CHAIN, .3, .9, .006, every=5), dict(picture=coat, pbrMetallicRoughness=dict(metallicFactor=0), extras=dict(layer=layer)), 10497)]
            raw = rig.build(data, made.write(data, pieces))[0]
            _, w, _, rows, texels = extra(raw)
            self.use(raw)
            wrong = total = 0
            high = len(texels) // 3 // w

            def coated(uvs):
                u, v = uvs[0]
                at = (int(v / 32767 * high) * w + int(u / 32767 * w)) * 3
                return texels[at] < texels[at + 1]
            for elbow in (0, 40, 80, 110):
                parts = limb.pose(15, elbow, axis=1)
                cloth, _ = self.paint(parts)
                for k in (1, 2):
                    for x in range(0, 290, 5):
                        for y in (-25, -12, 0, 12, 25):
                            p = limb.screen(limb.move(*parts[k], (x, y, 0)))
                            over = [(depth(p, t), coated(uvs)) for t, _, uvs in cloth if limb.inside(p, t)]
                            if over:
                                total += 1
                                # the coat belongs on top wherever it is at the surface, even where the coarse mesh dips in
                                near = min(d for d, _ in over) + 30
                                wrong += over[-1][1] != any(d < near and coat for d, coat in over)
            self.assertGreater(total, 800)
            tops[layer] = wrong / total
        self.assertLess(tops[1], .02)
        self.assertGreater(tops[0], 4 * tops[1])

    def width(self, raw, elbow):
        """How wide the limb looks across the elbow, along the line that halves the bend."""
        self.use(raw)
        parts = limb.pose(0, elbow, at=(-700, 0, 2000))
        shapes = [t for t, _, _ in self.paint(parts)[0]]
        x, y = limb.screen(parts[2][1])
        a = math.radians(elbow / 2 + 90)
        hit = [s / 4 for s in range(-400, 400) if any(limb.inside((x + math.cos(a) * s / 4, y + math.sin(a) * s / 4), t) for t in shapes)]
        return max(hit) - min(hit)

    def test_round_joints(self):
        """A bent elbow keeps its width. Plain blending flattens it."""
        data = profile()
        glb = made.write(data, [(made.grid(data, CHAIN), dict(picture=gradient(), pbrMetallicRoughness=dict(metallicFactor=0)), 10497)])
        flat, full = (rig.build(data, glb, roundness=r)[0] for r in (0., 1.))
        straight = self.width(full, 0)
        self.assertAlmostEqual(self.width(flat, 0), straight, delta=.5)
        for elbow in (70, 110, -110):
            with self.subTest(elbow):
                a, b = self.width(flat, elbow), self.width(full, elbow)
                self.assertGreater(b, .93 * straight)
                self.assertLess(a, b - .1 * straight)

    def test_turned_picture(self):
        """A bent limb turned on the screen looks the same, turned.

        Two parts can have opposite quaternions for nearly the same turn. Their mean is then the wrong way round.
        """
        def shape(degrees):
            whole = limb.turn(2, degrees)
            parts = [(limb.times(whole, m), limb.move(whole, (0, 0, 0), t)) for m, t in limb.pose(0, 80, at=(-500, 0, 2500))]
            return {tuple(uvs): t for t, _, uvs in self.paint(parts)[0]}
        still = shape(0)
        for degrees in (70, 130, 200, 250, 300):
            with self.subTest(degrees):
                turned, both = shape(degrees), limb.turn(2, -degrees)
                shared = still.keys() & turned.keys()
                self.assertGreater(len(shared), .95 * len(still))
                worst = max(math.dist(a[:2], limb.move(both, (0, 0, 0), b)[:2]) for k in shared for a, b in zip(still[k], turned[k]))
                self.assertLess(worst, 1)

    def test_no_roundness_is_the_old_way(self):
        data = profile()
        glb = rig.write_glb(data, *rig.mannequin(data))
        seen = []
        for options in (dict(legacy=True), dict(roundness=0.)):
            self.use(rig.build(data, glb, **options)[0])
            seen.append(self.paint(limb.pose(20, 80))[1])
        self.assertEqual(*seen)

    def test_squashed_part(self):
        """The game squashes a part between two poses. The joint follows, step by step, and stays round."""
        self.use(self.build())
        last = None
        for step in range(11):
            squash = [[1., 0., 0.], [0., 1 - .05 * step, 0.], [0., 0., 1.]]
            parts = [(limb.times(m, squash) if k == 2 else m, t) for k, (m, t) in enumerate(limb.pose(0, 60))]
            cloth = {tuple(uvs): t for t, _, uvs in self.paint(parts)[0]}
            self.assertGreater(len(cloth), 200)
            if last:
                shared = last.keys() & cloth.keys()
                self.assertGreater(len(shared), .8 * len(last))
                self.assertLess(max(math.dist(a[:2], b[:2]) for k in shared for a, b in zip(last[k], cloth[k])), 4)
            last = cloth

    def test_squashed_joint_stays_put(self):
        """A straight limb has no corner to cut, so round and plain agree to the pixel, whatever is squashed."""
        lean = limb.turn(2, 35)                         # the whole limb, so the squash is not along the screen
        for squash in ((1, .97, 1), (1, .6, 1.2), (1, 1.3, .5)):
            shown = []
            for roundness in (0., 1.):
                self.use(self.build(roundness=roundness))
                shape = [[float(i == j) * squash[i] for j in range(3)] for i in range(3)]
                parts = [(limb.times(lean, m), [*limb.move(lean, (0, 0, 0), t[:2] + [0])[:2], t[2]]) for m, t in limb.pose(0, 0)]
                shown.append(self.paint([(limb.times(m, shape) if k == 2 else m, t) for k, (m, t) in enumerate(parts)])[0])
            plain, rounded = ({tuple(uvs): t for t, _, uvs in x} for x in shown)
            self.assertEqual(plain.keys(), rounded.keys())
            self.assertLess(max(math.dist(a[:2], b[:2]) for k in plain for a, b in zip(plain[k], rounded[k])), .1)

    def test_flat_part(self):
        """Squashed flat, a part has no turn. What it moves is still drawn."""
        self.use(self.build())
        flat = [[1., 0., 0.], [0., .0005, 0.], [0., 0., 1.]]
        cloth, _ = self.paint([(limb.times(m, flat) if k == 2 else m, t) for k, (m, t) in enumerate(limb.pose(0, 60))])
        self.assertGreater(len(cloth), 100)
        self.assertTrue(all(math.isfinite(x) and abs(x) < 5000 for t, _, _ in cloth for v in t for x in v))

    def test_metal_shines(self):
        data, span = profile(), {}
        for metal in (0, 1):
            material = dict(pbrMetallicRoughness=dict(baseColorFactor=[.4, .15, .07, 1], metallicFactor=metal, roughnessFactor=.1))
            self.use(rig.build(data, made.write(data, [(made.grid(data, CHAIN), material, 10497)]))[0])
            red = [v[3][0] for t in self.paint(limb.pose(camera=limb.turn(0, 0)))[1] for v in t]
            span[metal] = min(red), max(red)
        self.assertLess(span[1][0], span[0][0])
        self.assertGreater(span[1][1], span[0][1] * 1.1)

    def test_damaged(self):
        good, parts = self.build(), limb.pose(10, 50)
        at, w, h, rows, texels = extra(good)
        bad = dict(cut=good[:-1], longer=good + b'\0', short=good[:at + 8])
        for name, where, value in (('width', at, 3), ('huge', at, 4096), ('no height', at + 4, 0), ('round', at + 8, 0x7FC00000), ('round 2', at + 8, 0x40000000),
                                   ('reserved', at + 12, 1), ('place', at + 16, 0x8000), ('mixed', at + 16, 0xFFFFFFFF)):
            bad[name] = good[:where] + struct.pack('<I', value) + good[where + 4:]
        for name, size in (('wide', (4096, 1)), ('uneven', (48, 16))):      # complete files, only the size is wrong
            start = at + 16 + len(rows) * 8
            bad[name] = good[:at] + struct.pack('<2I', *size) + good[at + 8:start] + bytes(size[0] * size[1] * 3)
        for name, raw in bad.items():
            with self.subTest(name):
                self.use(raw)
                self.work(parts)
                self.assertOriginal(self.show(self.packets(parts)))
                self.assertTrue(self.draw(base.FIELD, self.project(base.FIELD))[0])
        self.use(good)
        self.assertGreater(len(self.paint(parts)[0]), 200)

    def test_safe_as_before(self):
        """Uncertain parts keep the whole original, textured or not."""
        parts = limb.pose(10, 50)
        self.work(parts)
        packets = self.packets(parts)
        packets[2] = packets[2][0], [(x + 30, y) for x, y in packets[2][1]]
        self.assertOriginal(self.show(packets))
        self.assertOriginal(self.show(self.packets(parts), command=0x2A))
        self.lib.rm_reset()
        self.assertOriginal(self.show(self.packets(parts)))
        self.work(parts)
        self.assertTrue(all(tag for tag, _ in self.show(self.packets(parts))))


if __name__ == '__main__':
    unittest.main()
