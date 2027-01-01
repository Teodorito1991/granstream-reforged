"""GLB import, with made-up models only."""
import copy
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import rig_import as rig
from synthetic_rig import NAMES, profile


def unpack(glb):
    return rig.read_glb(glb)


def repack(doc, blob):
    text = json.dumps(doc).encode()
    text += b' ' * (-len(text) % 4)
    return (struct.pack('<4s2I', b'glTF', 2, 28 + len(text) + len(blob)) + struct.pack('<2I', len(text), 0x4E4F534A) + text
            + struct.pack('<2I', len(blob), 0x004E4942) + blob)


def skin(raw):
    """Vertices of a rig file: (place, normal, colour, {part: weight})."""
    _, parts, joints, polys, marks, vertices, *_ = rig.HEADER.unpack_from(raw)
    at = rig.HEADER.size + parts * 52 + joints * 32 + (polys + marks) * 8
    rows = [struct.unpack_from('<9f4B4f', raw, at + i * 56) for i in range(vertices)]
    return [(r[:3], r[3:6], r[6:9], {k: w for k, w in zip(r[9:13], r[13:]) if w}) for r in rows]


class Import(unittest.TestCase):
    def setUp(self):
        self.profile = profile()
        self.shape = rig.mannequin(self.profile)
        self.glb = rig.write_glb(self.profile, *self.shape)
        self.raw, self.report = rig.build(self.profile, self.glb)

    def same(self, raw, digits=5):
        for a, b in zip(skin(raw), skin(self.raw), strict=True):
            for x, y in zip(a[0] + a[1] + a[2], b[0] + b[1] + b[2]):
                self.assertAlmostEqual(x, y, digits)
            self.assertEqual(a[3].keys(), b[3].keys())

    def fails(self, pattern, glb, prof=None):
        with self.assertRaisesRegex(rig.RigError, pattern):
            rig.build(prof or self.profile, glb)

    def edited(self, change):
        doc, blob = unpack(self.glb)
        doc = copy.deepcopy(doc)
        return repack(doc, change(doc, blob) or blob)

    def test_round_trip(self):
        self.assertEqual(rig.check(self.raw), dict(parts=3, joints=2, vertices=self.report['vertices'],
                                                       triangles=self.report['triangles'], texture=(0, 0)))
        for (at, normal, colour, links), (p, c, w) in zip(skin(self.raw), self.shape[0], strict=True):
            for a, b in zip(at, p):
                self.assertAlmostEqual(a, b, 5)
            self.assertAlmostEqual(sum(links.values()), 1, 5)
            self.assertAlmostEqual(sum(n * n for n in normal), 1, 4)
            for a, b in zip(colour, c):
                self.assertAlmostEqual(a, rig.to_srgb(b), 5)
            for k, share in links.items():
                self.assertAlmostEqual(share, w[NAMES[k]], 3)
        self.assertEqual(rig.build(self.profile, self.glb)[0], self.raw)

    def test_armature_scale_and_turn(self):
        """Blender may keep a scale or turn on the armature object, undone in the inverse bind matrices or not."""
        half = 2 ** -.5

        def change(doc, blob):
            armature = doc['nodes'][1]
            armature.update(scale=[.01] * 3, rotation=[half, 0, 0, half])
            # children placed so that their world place is as before: q^-1 (x, y, z) = (x, z, -y)
            for n in doc['nodes'][2:]:
                x, y, z = n['translation']
                n['translation'] = [x * 100, z * 100, -y * 100]
            a = doc['accessors'][doc['skins'][0]['inverseBindMatrices']]
            start = doc['bufferViews'][a['bufferView']]['byteOffset']
            out = bytearray(blob)
            for i in range(a['count']):
                m = struct.unpack_from('<16f', blob, start + i * 64)
                x, y, z = m[12:15]
                # inverse of (turn, scale .01, place): rows of the turn's inverse times 100
                new = [100, 0, 0, 0, 0, 0, -100, 0, 0, 100, 0, 0, x * 100, z * 100, -y * 100, 1]
                struct.pack_into('<16f', out, start + i * 64, *new)
            return bytes(out)
        self.same(rig.build(self.profile, self.edited(change))[0], 4)

    def test_bone_roll_is_free(self):
        half = 2 ** -.5

        def change(doc, blob):
            last = doc['nodes'][4]
            last['rotation'] = [half, 0, 0, half]
            a = doc['accessors'][doc['skins'][0]['inverseBindMatrices']]
            at = doc['bufferViews'][a['bufferView']]['byteOffset'] + 2 * 64
            x, y, z = struct.unpack_from('<16f', blob, at)[12:15]
            out = bytearray(blob)
            struct.pack_into('<16f', out, at, 1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, x, z, -y, 1)
            return bytes(out)
        self.same(rig.build(self.profile, self.edited(change))[0])

    def test_extra_bones_follow_their_part(self):
        def change(doc, blob):
            doc['nodes'][4]['name'] = 'twist'
            doc['nodes'].append(dict(name='forearm.L', children=[4], translation=doc['nodes'][4]['translation']))
            doc['nodes'][4]['translation'] = [0, 0, 0]
            doc['nodes'][3]['children'] = [len(doc['nodes']) - 1]
            doc['skins'][0]['joints'].append(len(doc['nodes']) - 1)
            doc['skins'][0].pop('inverseBindMatrices')
        # Without inverse matrices the mesh moves, so only the links are checked here.
        links = [v[3].keys() for v in skin(rig.build(self.profile, self.edited(change))[0])]
        self.assertEqual(links, [v[3].keys() for v in skin(self.raw)])

    def test_moved_rest_pose(self):
        self.fails('starts 5.0 cm away', self.edited(lambda d, b: d['nodes'][4]['translation'].__setitem__(1, .05)))

    def test_wrong_names(self):
        self.fails('outside the profile', self.edited(lambda d, b: d['nodes'][2].update(name='Bone')))

    def test_unweighted(self):
        def change(doc, blob):
            view = doc['bufferViews'][doc['accessors'][doc['meshes'][0]['primitives'][0]['attributes']['WEIGHTS_0']]['bufferView']]
            out = bytearray(blob)
            out[view['byteOffset']:view['byteOffset'] + 16] = bytes(16)
            return bytes(out)
        self.fails('no weight', self.edited(change))

    def test_separate_objects(self):
        """A mesh parented to a bone moves with that bone alone."""
        def change(doc, blob):
            at = doc['nodes'][4]['translation']
            doc['nodes'][0].pop('skin')
            doc['nodes'][0]['translation'] = [-(200 + at[0] * 1000) / 1000, 0, 0]
            doc['nodes'][4]['children'] = [0]
            doc['scenes'][0]['nodes'] = [1]
            doc.pop('skins')
        raw, report = rig.build(self.profile, self.edited(change))
        self.same_places = [v[0] for v in skin(raw)]
        self.assertEqual(report['replaces'], ['forearm_l'])
        for a, b in zip(self.same_places, self.shape[0], strict=True):
            self.assertAlmostEqual(a[0], b[0][0], 5)

    def test_texture_becomes_colours(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow is not installed')
        picture = io.BytesIO()
        Image.new('RGB', (4, 4), (255, 0, 51)).save(picture, 'PNG')

        def change(doc, blob):
            count = doc['accessors'][0]['count']
            png = picture.getvalue()
            png += b'\0' * (-len(png) % 4)
            doc['bufferViews'] += [dict(buffer=0, byteOffset=len(blob), byteLength=len(png)),
                                   dict(buffer=0, byteOffset=len(blob) + len(png), byteLength=count * 8)]
            doc['accessors'].append(dict(bufferView=len(doc['bufferViews']) - 1, componentType=5126, count=count, type='VEC2'))
            doc['images'], doc['textures'] = [dict(bufferView=len(doc['bufferViews']) - 2, mimeType='image/png')], [dict(source=0)]
            doc['materials'][0]['pbrMetallicRoughness']['baseColorTexture'] = dict(index=0)
            have = doc['meshes'][0]['primitives'][0]['attributes']
            have['TEXCOORD_0'] = len(doc['accessors']) - 1
            have.pop('COLOR_0')
            return blob + png + bytes(count * 8)
        for legacy in (True, False):
            raw, report = rig.build(self.profile, self.edited(change), legacy=legacy)
            for a, b in zip(skin(raw)[0][2], (1, 0, .2)):
                self.assertAlmostEqual(a, b, 3)
            self.assertEqual(raw[:4], b'RMR1' if legacy else b'RMR2')
            self.assertEqual('one colour per vertex' in ' '.join(report['notes']), legacy)

    def test_malformed(self):
        self.fails('not a GLB', b'nothing here, only some text')
        self.fails('damaged', self.glb[:-4])
        self.fails('compression', self.edited(lambda d, b: d.update(extensionsRequired=['KHR_draco_mesh_compression'])))
        self.fails('cut short', self.edited(lambda d, b: d['accessors'][0].update(count=100000)))
        self.fails('another file', self.edited(lambda d, b: d['buffers'][0].update(uri='body.bin')))
        self.fails('hierarchy', self.edited(lambda d, b: d['nodes'][4].update(children=[2])))
        self.fails('damaged or unusual', self.edited(lambda d, b: d['meshes'][0]['primitives'][0]['attributes'].update(POSITION=999)))
        self.fails('no mesh', self.edited(lambda d, b: d['nodes'][0].pop('mesh')))

    def test_bad_profiles(self):
        mirrored, stretched = profile(), profile()
        mirrored['parts'][0]['bind'][0][0] = -1.
        stretched['parts'][1]['bind'][0][0] = 2.
        self.fails('mirrored', self.glb, mirrored)
        self.fails('plain rotation', self.glb, stretched)
        self.fails('not a rig profile', self.glb, dict(format='other'))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            (temp / 'p.json').write_text(json.dumps(self.profile))
            run = lambda *a: subprocess.run([sys.executable, ROOT / 'tools' / 'rig_import.py', *a], cwd=temp, capture_output=True, text=True)
            self.assertEqual(run('template', 'p.json', 'm.glb', '--limb', 'forearm_l').returncode, 0)
            self.assertEqual(run('build', 'p.json', 'm.glb', 'b.rig', '--replace', 'forearm_l,upper_arm_l').returncode, 0)
            self.assertIn("'parts': 3", run('check', 'b.rig').stdout)
            (temp / 'm.glb').write_bytes(b'broken')
            failed = run('build', 'p.json', 'm.glb', 'c.rig')
            self.assertIn('Error: This is not a GLB', failed.stderr)
            self.assertFalse((temp / 'c.rig').exists())


if __name__ == '__main__':
    unittest.main()
