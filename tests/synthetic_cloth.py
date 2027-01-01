"""A made-up clothed limb or body: patterned cloth, a coat layer over it and metal bands. Needs Pillow.

Every shape and picture is computed here. Nothing comes from the game.
"""
import io
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import rig_import as rig

AROUND = 20


def cloth(size=256, base=(36, 128, 132), line=(226, 176, 60)):
    """A weave with thin stripes, a dotted hem and a small ring: details far below one vertex."""
    from PIL import Image, ImageDraw
    picture = Image.new('RGB', (size, size), base)
    draw, unit = ImageDraw.Draw(picture), size / 64
    dark = tuple(c * 3 // 4 for c in base)
    for i in range(0, 64, 4):
        draw.rectangle([i * unit, 0, (i + 1) * unit - 1, size], fill=dark)
    for y in (6, 9, 52):
        draw.rectangle([0, y * unit, size, (y + 1) * unit - 1], fill=line)
    for i in range(0, 64, 8):
        draw.ellipse([(i + 2) * unit, 56 * unit, (i + 6) * unit, 60 * unit], fill=line)
    draw.ellipse([22 * unit, 22 * unit, 42 * unit, 42 * unit], outline=(240, 240, 230), width=max(1, round(1.5 * unit)))
    return picture


def grid(profile, chain, start=0., stop=1., out=0., repeat=(2, 4), every=1):
    """Part of a limb of the mannequin as an open sleeve with UVs, moved outwards by `out` metres.
    `every` keeps one ring in so many, for a coarser mesh."""
    V, _ = rig.mannequin(profile, [chain])
    rows = 19 if len(chain) == 2 else 35        # as the mannequin makes a trunk or a limb
    centre = [[sum(V[i * AROUND + k][0][a] for k in range(AROUND)) / AROUND for a in range(3)] for i in range(rows)]
    first, last = round(start * (rows - 1)), round(stop * (rows - 1))
    points, normals, uvs, weights, faces = [], [], [], [], []
    kept = [*range(first, last, every), last]
    for i in kept:
        for k in range(AROUND + 1):
            p, _, w = V[i * AROUND + k % AROUND]
            n = rig.unit(rig.sub(p, centre[i]))
            points.append([a + out * b for a, b in zip(p, n)])
            normals.append(n)
            uvs.append((repeat[0] * k / AROUND, repeat[1] * i / (rows - 1)))
            weights.append(w)
    for i in range(len(kept) - 1):
        for k in range(AROUND):
            a = i * (AROUND + 1) + k
            b, c, d = a + 1, a + AROUND + 1, a + AROUND + 2
            for t in ((a, b, d), (a, d, c)):
                n = rig.cross(rig.sub(points[t[1]], points[t[0]]), rig.sub(points[t[2]], points[t[0]]))
                faces.append(t if sum(x * y for x, y in zip(n, normals[t[0]])) > 0 else (t[0], t[2], t[1]))
    return points, normals, uvs, weights, faces


def write(profile, pieces):
    """A skinned GLB. A piece: (mesh, material with an optional Pillow image under 'picture', image wrap)."""
    profile = rig.load_profile(profile)
    plain = rig.write_glb(profile, *rig.mannequin(profile, None))
    doc, blob = rig.read_glb(plain)
    doc, blob = json.loads(json.dumps(doc)), bytearray(blob)
    names = [p['name'] for p in profile['parts']]

    def view(raw):
        blob.extend(b'\0' * (-len(blob) % 4))
        doc['bufferViews'].append(dict(buffer=0, byteOffset=len(blob), byteLength=len(raw)))
        blob.extend(raw)
        return len(doc['bufferViews']) - 1

    def put(rows, kind, code):
        raw = b''.join(struct.pack(f"<{len(r)}{rig.COMPONENT[code]}", *r) for r in rows)
        doc['accessors'].append(dict(bufferView=view(raw), componentType=code, count=len(rows), type=kind))
        return len(doc['accessors']) - 1
    doc.update(materials=[], images=[], textures=[], samplers=[])
    primitives = []
    for (points, normals, uvs, weights, faces), material, wrap in pieces:
        material = json.loads(json.dumps({k: v for k, v in material.items() if k != 'picture'})) | {k: v for k, v in material.items() if k == 'picture'}
        picture = material.pop('picture', None)
        if picture:
            raw = io.BytesIO()
            picture.save(raw, 'PNG')
            doc['images'].append(dict(bufferView=view(raw.getvalue()), mimeType='image/png'))
            doc['samplers'].append(dict(wrapS=wrap, wrapT=wrap))
            doc['textures'].append(dict(source=len(doc['images']) - 1, sampler=len(doc['samplers']) - 1))
            material.setdefault('pbrMetallicRoughness', {}).setdefault('baseColorTexture', {})['index'] = len(doc['textures']) - 1
        doc['materials'].append(material)
        links = []
        for w in weights:
            top = sorted(((names.index(n), x) for n, x in w.items() if x > 1e-4), key=lambda x: -x[1])[:4]
            total = sum(x for _, x in top)
            links.append(([k for k, _ in top] + [0] * (4 - len(top)), [x / total for _, x in top] + [0.] * (4 - len(top))))
        primitives.append(dict(material=len(doc['materials']) - 1, indices=put([(k,) for t in faces for k in t], 'SCALAR', 5125), attributes=dict(
            POSITION=put(points, 'VEC3', 5126), NORMAL=put(normals, 'VEC3', 5126), TEXCOORD_0=put(uvs, 'VEC2', 5126),
            JOINTS_0=put([x[0] for x in links], 'VEC4', 5121), WEIGHTS_0=put([x[1] for x in links], 'VEC4', 5126))))
    doc['meshes'] = [dict(name='clothes', primitives=primitives)]
    doc['buffers'][0]['byteLength'] = len(blob)
    text = json.dumps(doc).encode()
    text += b' ' * (-len(text) % 4)
    return (struct.pack('<4s2I', b'glTF', 2, 28 + len(text) + len(blob)) + struct.pack('<2I', len(text), 0x4E4F534A) + text
            + struct.pack('<2I', len(blob), 0x004E4942) + bytes(blob))


def clothed(profile, layer=1, size=256):
    """Every limb of the profile in cloth, with a coat and bands over it."""
    names = {p['name'] for p in rig.load_profile(profile)['parts']}
    pieces = []
    under = dict(name='shirt', picture=cloth(size), pbrMetallicRoughness=dict(metallicFactor=0))
    coat = dict(name='coat', picture=cloth(size, (20, 82, 96), (196, 110, 62)), pbrMetallicRoughness=dict(metallicFactor=0), extras=dict(layer=layer))
    copper = dict(name='copper', pbrMetallicRoughness=dict(baseColorFactor=[.58, .21, .09, 1], metallicFactor=1, roughnessFactor=.25), extras=dict(layer=layer * 2))
    for chain in rig.CHAINS:
        if not set(chain) <= names:
            continue
        trunk = len(chain) == 2
        pieces.append((grid(profile, chain, repeat=(4, 2) if trunk else (2, 4)), under, 10497))
        pieces.append((grid(profile, chain, .2, .7, .008, (4, 2) if trunk else (2, 4)), coat, 10497))
        pieces.append((grid(profile, chain, .66, .72, .014), copper, 10497))
    return write(profile, pieces)
