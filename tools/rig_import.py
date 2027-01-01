"""Turn a rigged Blender GLB into eon_body.rig for the articulated renderer.

    python tools/rig_import.py template profile.json mannequin.glb
    python tools/rig_import.py build profile.json model.glb eon_body.rig [--replace part,part]
    python tools/rig_import.py check eon_body.rig

The profile names the character's parts, where they are in the modelling stance, and how the renderer recognizes them.
It comes from the player's own disc and stays local. See docs/ARTICULATED.md and docs/CLOTH.md.
Standard library only, and Pillow for models with image textures.

build writes RMR3, which carries textures and, if the profile has the battle figure, a second rig for fights.
For older cores add --format 2 (textures, exploration only) or --format 1 (colours by vertex). See docs/BATTLE.md.
"""
import argparse
import io
import json
import math
from pathlib import Path
import struct

PROFILE = 'reforged-rig-profile-1'
MAX_BYTES = 64 << 20
ATLAS = 2048             # largest texture: the renderer's limit
GUTTER = 16              # around each picture, so that smaller levels do not mix neighbours
LAYER = 20.              # how much nearer, in game units, each clothing layer is drawn
UV_TOP, UV_NONE = 32767, 65535
LIMIT = 40000            # vertices, and triangles: the renderer's limit
COMPONENT = {5120: 'b', 5121: 'B', 5122: 'h', 5123: 'H', 5125: 'I', 5126: 'f'}
WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
LIGHT = dict(direction=[-.45, -.75, -.5], ambient=.5, diffuse=.62)
HEADER = struct.Struct('<4s6I5f')
EXTRA = struct.Struct('<2IfI')
BATTLE = struct.Struct('<4I')
IDENTITY = [[1., 0., 0., 0.], [0., 1., 0., 0.], [0., 0., 1., 0.]]


class RigError(ValueError):
    pass


def need(ok, message):
    if not ok:
        raise RigError(message)


# ---- small 3x4 matrices, rows first
def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) + (a[i][3] if j == 3 else 0.) for j in range(4)] for i in range(3)]


def apply(m, p, w=1.):
    return [m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] * w for i in range(3)]


def det(m):
    return sum(m[0][i] * (m[1][(i + 1) % 3] * m[2][(i + 2) % 3] - m[1][(i + 2) % 3] * m[2][(i + 1) % 3]) for i in range(3))


def unit(v):
    size = math.sqrt(sum(x * x for x in v))
    return [x / size for x in v] if size > 1e-12 else [0., 0., 0.]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


def to_part(part, units):
    """From the stance in metres to the part's own space in game units. Parts are turned and moved, never scaled."""
    b = part['bind']
    return [[b[k][i] * units for k in range(3)] + [-sum(b[k][i] * b[k][3] for k in range(3))] for i in range(3)]


# ---- profile
def check_figure(parts, joints):
    need(isinstance(parts, list) and 0 < len(parts) <= 22, 'The profile needs 1 to 22 parts.')
    names = [p['name'] for p in parts]
    need(len(set(names)) == len(names), 'Two parts in the profile share a name.')
    for p in parts:
        b = p['bind']
        for i in range(3):
            for j in range(3):
                dot = sum(b[k][i] * b[k][j] for k in range(3))
                need(abs(dot - (i == j)) < 1e-3, f'Part {p["name"]} is not a plain rotation.')
        need(det(b) > 0, f'Part {p["name"]} is mirrored.')
    for j in joints:
        need(j['a'] in names and j['b'] in names and j['a'] != j['b'] and j['tolerance'] > 0, 'A joint in the profile is invalid.')


def load_profile(source):
    data = source if isinstance(source, dict) else json.loads(Path(source).read_text('utf-8'))
    need(isinstance(data, dict) and data.get('format') == PROFILE, 'This is not a rig profile.')
    check_figure(data.get('parts'), data['joints'])
    names = {p['name'] for p in data['parts']}
    fight = data.get('battle')
    if fight:
        check_figure(fight['parts'], fight['joints'])
        own = {p['name'] for p in fight['parts']}
        for p in fight['parts']:
            if p.get('held'):
                continue            # a weapon: not replaced, only sorted with the body
            need(p['follows'] in names, f'Battle part {p["name"]} follows an unknown part.')
            need(p.get('on', p['name']) in own, f'Battle part {p["name"]} is on an unknown part.')
            need(.2 < p.get('stretch', 1.) < 5, f'Battle part {p["name"]} is stretched too far.')
    need(data['units_per_metre'] > 0, 'The profile has no scale.')
    return data


# ---- GLB
def read_glb(source):
    raw = source if isinstance(source, bytes) else Path(source).read_bytes()
    need(len(raw) <= MAX_BYTES, 'The GLB is larger than 64 MiB.')
    need(len(raw) >= 20 and raw[:4] == b'glTF', 'This is not a GLB file. Export as glTF Binary (.glb).')
    version, size = struct.unpack_from('<2I', raw, 4)
    need(version == 2 and size == len(raw), 'The GLB is damaged or not version 2.')
    at, chunks = 12, {}
    while at + 8 <= size:
        length, kind = struct.unpack_from('<2I', raw, at)
        need(at + 8 + length <= size, 'The GLB is cut short.')
        chunks.setdefault(kind, raw[at + 8:at + 8 + length])
        at += 8 + length
    try:
        doc = json.loads(chunks[0x4E4F534A].decode('utf-8'))
    except (KeyError, ValueError) as error:
        raise RigError('The GLB has no readable description.') from error
    extra = [e for e in doc.get('extensionsRequired', []) if not e.startswith('KHR_materials_') and e != 'KHR_texture_transform']
    need(not extra, f'Export without {", ".join(extra)}. Turn off compression.')
    return doc, chunks.get(0x004E4942, b'')


def view_bytes(doc, blob, index):
    view = doc['bufferViews'][index]
    need(view.get('buffer', 0) == 0 and 'uri' not in doc['buffers'][0], 'The GLB keeps data in another file.')
    start, size = view.get('byteOffset', 0), view['byteLength']
    need(0 <= start and 0 <= size and start + size <= len(blob), 'The GLB is cut short.')
    return blob[start:start + size], view.get('byteStride')


def accessor(doc, blob, index):
    a = doc['accessors'][index]
    need('sparse' not in a and 'bufferView' in a, 'Sparse data is not supported.')
    raw, stride = view_bytes(doc, blob, a['bufferView'])
    kind, width, count = COMPONENT[a['componentType']], WIDTH[a['type']], a['count']
    item = struct.Struct(f'<{width}{kind}')
    stride, at = stride or item.size, a.get('byteOffset', 0)
    need(stride >= item.size and at >= 0 and 0 <= count <= 1000000
         and (not count or at + (count - 1) * stride + item.size <= len(raw)), 'The GLB is cut short.')
    out = [item.unpack_from(raw, at + i * stride) for i in range(count)]
    if a.get('normalized') and kind != 'f':
        top = (1 << (8 * item.size // width - kind.islower())) - 1
        out = [tuple(max(x / top, -1.) for x in row) for row in out]
    need(kind != 'f' or all(math.isfinite(x) for row in out for x in row), 'The GLB holds invalid numbers.')
    return out


def local_matrix(node):
    if 'matrix' in node:
        m = node['matrix']
        return [[float(m[c * 4 + r]) for c in range(4)] for r in range(3)]
    x, y, z, w = node.get('rotation', (0., 0., 0., 1.))
    s, t = node.get('scale', (1., 1., 1.)), node.get('translation', (0., 0., 0.))
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][j] * s[j] for j in range(3)] + [float(t[i])] for i in range(3)]


def to_srgb(c):
    c = min(max(c, 0.), 1.)
    return c * 12.92 if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055


def to_linear(c):
    return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4


def uv_matrix(info):
    """KHR_texture_transform, which Blender writes for a Mapping node. Rows of u and v."""
    t = info.get('extensions', {}).get('KHR_texture_transform', {})
    (x, y), (sx, sy), a = t.get('offset', (0., 0.)), t.get('scale', (1., 1.)), t.get('rotation', 0.)
    c, n = math.cos(a), math.sin(a)
    return (sx * c, sy * n, x, -sx * n, sy * c, y), t.get('texCoord', info.get('texCoord', 0))


def pillow():
    try:
        from PIL import Image, ImageChops
    except ImportError as error:
        raise RigError('Install Pillow to import a model with image textures.') from error
    return Image, ImageChops


def tile(Image, picture, i, j, wrap):
    """The picture as it looks i tiles across and j tiles down, for each way of repeating."""
    w, h = picture.size
    if wrap[0] == 33648 and i % 2:
        picture = picture.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if wrap[1] == 33648 and j % 2:
        picture = picture.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    if wrap[0] == 33071 and i:
        x = 0 if i < 0 else w - 1
        picture = picture.crop((x, 0, x + 1, h)).resize((w, h))
    if wrap[1] == 33071 and j:
        y = 0 if j < 0 else h - 1
        picture = picture.crop((0, y, w, y + 1)).resize((w, h))
    return picture


class Atlas:
    """All the model's pictures in one texture, each with the part of it that is used and its surroundings."""

    def __init__(self, sheets, size=ATLAS):
        self.sheets, self.note = sheets, None
        Image, _ = pillow()
        scale = 1.
        while True:
            plan = self.plan(scale, size)
            if plan:
                break
            scale *= .9
            need(scale > .02, 'The textures repeat too often to fit. Repeat them less, or bake them.')
        if scale < 1:
            self.note = f'Textures were reduced to {scale * 100:.0f}% to fit {size} by {size}.'
        self.width, self.height, self.spots = plan
        self.picture = Image.new('RGB', (self.width, self.height), (128, 128, 128))
        for sheet, (x, y, w, h, left, top, tw, th) in zip(sheets, self.spots):
            source = sheet['picture']
            if source.size != (tw, th):
                source = source.resize((tw, th), Image.Resampling.LANCZOS)
            need((w // tw + 2) * (h // th + 2) <= 20000, 'A texture repeats too often. Use a larger picture with more repeats in it.')
            spot = Image.new('RGB', (w, h))
            for j in range(top // th, (top + h - 1) // th + 1):
                for i in range(left // tw, (left + w - 1) // tw + 1):
                    spot.paste(tile(Image, source, i, j, sheet['wrap']), (i * tw - left, j * th - top))
            self.picture.paste(spot, (x, y))
        # What a vertex shows without the texture: the mean of its surroundings.
        self.small = self.picture.reduce(8)
        self.pixels = self.small.load()

    def plan(self, scale, size):
        """Where every picture goes: x, y, width and height there, and what it shows, in its own pixels."""
        boxes = []
        for sheet in self.sheets:
            w, h = (max(1, round(n * scale)) for n in sheet['picture'].size)
            u0, v0, u1, v1 = sheet['box']
            left, top = math.floor(u0 * w) - GUTTER, math.floor(v0 * h) - GUTTER
            wide, high = (-(-(math.ceil(b * n) + GUTTER - a) // 16) * 16 for a, b, n in ((left, u1, w), (top, v1, h)))
            boxes.append((wide, high, left, top, w, h))
        side = 32
        shapes = []
        while side <= size:
            shapes += [(side, side // 2), (side, side)] if side > 32 else [(side, side)]
            side *= 2
        order = sorted(range(len(boxes)), key=lambda k: (-boxes[k][1], k))
        for width, height in shapes:
            x = y = row = 0
            spots = [None] * len(boxes)
            for k in order:
                w, h, *rest = boxes[k]
                if x + w > width:
                    x, y, row = 0, y + row, 0
                if w > width or y + h > height:
                    break
                spots[k] = (x, y, w, h, *rest)
                x, row = x + w, max(row, h)
            else:
                return width, height, spots
        return None

    def at(self, k, uv):
        """Where in the texture, and the mean colour there."""
        x, y, w, h, left, top, tw, th = self.spots[k]
        u = min(max((x + uv[0] * tw - left) / self.width, 0.), 1.)
        v = min(max((y + uv[1] * th - top) / self.height, 0.), 1.)
        mean = self.pixels[min(int(u * self.small.width), self.small.width - 1), min(int(v * self.small.height), self.small.height - 1)]
        return round(u * UV_TOP), round(v * UV_TOP), [c / 255 for c in mean]


def plain(name):
    return ''.join(c if c.isalnum() else '_' for c in name.lower()).strip('_')


class Model:
    """A GLB at its rest pose, with every vertex tied to parts of the profile."""

    def __init__(self, doc, blob, profile):
        self.doc, self.blob, self.notes = doc, blob, []
        self.names = [p['name'] for p in profile['parts']]
        nodes = doc.get('nodes', [])
        self.parent = {}
        for i, node in enumerate(nodes):
            for child in node.get('children', []):
                need(0 <= child < len(nodes) and child not in self.parent, 'The GLB has a broken hierarchy.')
                self.parent[child] = i
        self.world = {}
        for i in range(len(nodes)):
            self.place(i)
        lookup = {plain(n): i for i, n in enumerate(self.names)}
        self.own = {i: lookup.get(plain(n.get('name', ''))) for i, n in enumerate(nodes)}
        self.vertices, self.triangles, self.images, self.sheets = [], [], {}, {}
        for i, node in enumerate(nodes):
            if 'mesh' in node:
                self.add_mesh(i, node)
        joints = {j for s in doc.get('skins', []) for j in s['joints']}
        self.origins = {self.own[i]: [self.world[i][k][3] for k in range(3)]
                        for i in sorted(joints or range(len(nodes))) if self.own[i] is not None and 'mesh' not in nodes[i]}

    def place(self, i):
        chain = [i]
        while chain[-1] in self.parent and chain[-1] not in self.world:
            chain.append(self.parent[chain[-1]])
            need(len(chain) <= 1000, 'The GLB has a broken hierarchy.')
        for n in reversed(chain):
            if n not in self.world:
                local = local_matrix(self.doc['nodes'][n])
                self.world[n] = mul(self.world[self.parent[n]], local) if n in self.parent else local

    def part_of(self, node):
        """Twist bones, fingers and toes follow the nearest named part above them."""
        while node is not None:
            if self.own[node] is not None:
                return self.own[node]
            node = self.parent.get(node)
        return None

    def image(self, texture):
        """An image of the GLB and how it repeats."""
        Image, _ = pillow()
        texture = self.doc['textures'][texture]
        source = texture.get('source')
        need(source is not None, 'Use PNG or JPEG textures.')
        if source not in self.images:
            image = self.doc['images'][source]
            need('bufferView' in image, 'Pack the textures into the GLB.')
            try:
                picture = Image.open(io.BytesIO(view_bytes(self.doc, self.blob, image['bufferView'])[0]))
                need(picture.width * picture.height <= 8192 * 8192, 'A texture is larger than 8192 by 8192.')
                self.images[source] = picture.convert('RGB')
            except (OSError, SyntaxError) as error:
                raise RigError('A texture in the GLB cannot be read.') from error
        sampler = self.doc['samplers'][texture['sampler']] if 'sampler' in texture else {}
        return source, (sampler.get('wrapS', 10497), sampler.get('wrapT', 10497))

    def sheet(self, label, material):
        """The picture a material shows: (index, matrix, UV set, how it repeats), or None."""
        base, shade = material.get('pbrMetallicRoughness', {}).get('baseColorTexture'), material.get('occlusionTexture')
        for name, key in (('Normal', 'normalTexture'), ('Glow', 'emissiveTexture')):
            if key in material:
                self.notes.append(f'{label}: {name} maps are ignored.')
        if 'metallicRoughnessTexture' in material.get('pbrMetallicRoughness', {}):
            self.notes.append(f'{label}: metallic and roughness maps are ignored. Their sliders are used.')
        if base and shade and uv_matrix(base) != uv_matrix(shade):
            self.notes.append(f'{label}: the occlusion map is ignored, because it has other UVs than the colour.')
            shade = None
        info = base or shade
        if not info:
            return None
        matrix, channel = uv_matrix(info)
        source, wrap = self.image(info['index'])
        strength = float(shade.get('strength', 1.)) if shade else 0.
        dark = self.image(shade['index'])[0] if shade else None
        key = (source if base else None, dark, strength, wrap)
        if key not in self.sheets:
            Image, ImageChops = pillow()
            picture = self.images[source]
            if shade:
                # Occlusion is linear light; the colours are not.
                curve = [round(255 * to_srgb(1 + strength * (i / 255 - 1))) for i in range(256)]
                grey = self.images[dark].getchannel('R').point(curve)
                grey = grey.resize(picture.size, Image.Resampling.BILINEAR) if grey.size != picture.size else grey
                grey = Image.merge('RGB', (grey,) * 3)
                picture = ImageChops.multiply(picture, grey) if base else grey
            self.sheets[key] = dict(index=len(self.sheets), picture=picture, wrap=wrap, box=[math.inf, math.inf, -math.inf, -math.inf])
        return self.sheets[key], matrix, channel

    def add_mesh(self, index, node):
        doc, blob = self.doc, self.blob
        mesh = doc['meshes'][node['mesh']]
        if 'skin' in node:
            skin = doc['skins'][node['skin']]
            joints = skin['joints']
            inverse = [(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)] * len(joints)
            if 'inverseBindMatrices' in skin:
                inverse = accessor(doc, blob, skin['inverseBindMatrices'])
            need(len(inverse) >= len(joints), 'The skin is incomplete.')
            pose = [mul(self.world[j], [[m[c * 4 + r] for c in range(4)] for r in range(3)]) for j, m in zip(joints, inverse)]
            parts = [self.part_of(j) for j in joints]
        else:
            pose, parts = [self.world[index]], [self.part_of(index)]
        for primitive in mesh['primitives']:
            self.add_primitive(mesh.get('name', 'mesh'), primitive, 'skin' in node, pose, parts)

    def add_primitive(self, label, primitive, skinned, pose, parts):
        doc, blob, have = self.doc, self.blob, primitive['attributes']
        need(primitive.get('mode', 4) == 4, f'{label}: export triangles.')
        read = lambda key: accessor(doc, blob, have[key]) if key in have else None
        points, normals, colours = read('POSITION'), read('NORMAL'), read('COLOR_0')
        need(points, f'{label} has no vertices.')
        index = [i[0] for i in accessor(doc, blob, primitive['indices'])] if 'indices' in primitive else list(range(len(points)))
        need(len(index) % 3 == 0 and max(index, default=0) < len(points), f'{label} has broken triangles.')
        material = doc['materials'][primitive['material']] if 'material' in primitive else {}
        factor = material.get('pbrMetallicRoughness', {}).get('baseColorFactor', (.8, .8, .8, 1.) if not material else (1., 1., 1., 1.))
        if material.get('alphaMode', 'OPAQUE') != 'OPAQUE':
            self.notes.append(f'{label}: transparency is ignored.')
        sheet = self.sheet(label, material)
        uvs = read(f'TEXCOORD_{sheet[2]}') if sheet else None
        need(not sheet or uvs, f'{label} has a texture but no UV map.')
        if sheet:
            uvs = self.place_uvs(uvs, index, *sheet[:2])
        extras = material.get('extras') if isinstance(material.get('extras'), dict) else {}
        metal = material.get('pbrMetallicRoughness', {}) if material else dict(metallicFactor=0.)
        gloss = round(255 * min(max(float(metal.get('metallicFactor', 1.)), 0.), 1.) * (1 - min(max(float(metal.get('roughnessFactor', 1.)), 0.), 1.)))
        bias = float(extras.get('depth_bias', 0.)) + LAYER * float(extras.get('layer', 0.))
        need(abs(bias) <= 200, f'{label}: layer and depth_bias must come to between -200 and 200.')
        links, sets = [], 0
        while skinned and f'JOINTS_{sets}' in have:
            links.append((accessor(doc, blob, have[f'JOINTS_{sets}']), accessor(doc, blob, have[f'WEIGHTS_{sets}'])))
            sets += 1
        need(not skinned or links, f'{label} has an armature but no weights.')
        for values in [normals, colours, uvs, *[x for pair in links for x in pair]]:
            need(values is None or len(values) == len(points), f'{label} is inconsistent.')
        base, flips = len(self.vertices), 0
        for i, p in enumerate(points):
            pairs = [(j, w) for js, ws in links for j, w in zip(js[i], ws[i]) if w > 0] if skinned else [(0, 1.)]
            total = sum(w for _, w in pairs)
            need(total > .01, f'{label}: a vertex has no weight. Parent the mesh with automatic weights, or assign it.')
            at, normal, by = [0.] * 3, [0.] * 3, {}
            for j, w in pairs:
                need(j < len(pose) and parts[j] is not None,
                     f'{label} follows a bone outside the profile. Use the names {", ".join(self.names)}.')
                w /= total
                q = apply(pose[j], p)
                n = apply(pose[j], normals[i], 0.) if normals else [0.] * 3
                for k in range(3):
                    at[k] += w * q[k]
                    normal[k] += w * n[k]
                by[parts[j]] = by.get(parts[j], 0.) + w
            top = sorted(by.items(), key=lambda x: -x[1])[:4]
            total = sum(w for _, w in top)
            colour = [float(c) for c in factor[:3]]
            if colours:
                colour = [a * b for a, b in zip(colour, colours[i])]
            self.vertices.append([at, unit(normal), [to_srgb(c) for c in colour], [(k, w / total) for k, w in top],
                                  (sheet[0]['index'] if sheet else None, uvs[i] if sheet else None, gloss)])
        flips = det(pose[0]) < 0
        for i in range(0, len(index), 3):
            a, b, c = (base + k for k in index[i:i + 3])
            if flips:
                b, c = c, b
            if len({a, b, c}) == 3:
                self.triangles.append((a, b, c, bias))
                if material.get('doubleSided') and extras.get('both_sides'):
                    self.triangles.append((a, c, b, bias))
        if not normals:
            for a, b, c, _ in self.triangles:
                if a >= base:
                    n = cross(sub(self.vertices[b][0], self.vertices[a][0]), sub(self.vertices[c][0], self.vertices[a][0]))
                    for k in (a, b, c):
                        self.vertices[k][1] = [x + y for x, y in zip(self.vertices[k][1], n)]
            for v in self.vertices[base:]:
                v[1] = unit(v[1])


    def place_uvs(self, uvs, index, sheet, m):
        """The picture's own coordinates. Islands that lie whole tiles away come back, so that less has to be kept."""
        uvs = [(m[0] * u + m[1] * v + m[2], m[3] * u + m[4] * v + m[5]) for u, v in uvs]
        above = list(range(len(uvs)))

        def top(i):
            while above[i] != i:
                above[i] = above[above[i]]
                i = above[i]
            return i
        for i in range(0, len(index), 3):
            a = top(index[i])
            above[top(index[i + 1])] = a
            above[top(index[i + 2])] = a
        islands = {}
        for i in set(index):
            islands.setdefault(top(i), []).append(i)
        box = sheet['box']
        for island in islands.values():
            for axis in (0, 1):
                low = min(uvs[i][axis] for i in island)
                step = {10497: 1, 33648: 2}.get(sheet['wrap'][axis])
                move = math.floor(low / step + 1e-6) * step if step else 0
                for i in island:
                    uvs[i] = (uvs[i][0] - move, uvs[i][1]) if axis == 0 else (uvs[i][0], uvs[i][1] - move)
                box[axis] = min(box[axis], *(uvs[i][axis] for i in island))
                box[axis + 2] = max(box[axis + 2], *(uvs[i][axis] for i in island))
        need(all(abs(x) < 4096 for x in box if math.isfinite(x)), 'A texture repeats too often.')
        return uvs


def weld(vertices):
    """Points at one place move as one, or a seam between two pieces opens when the joint bends."""
    places, changed = {}, 0
    for v in vertices:
        places.setdefault(tuple(round(x * 1e4) for x in v[0]), []).append(v)
    for group in places.values():
        first = dict(group[0][3])
        if all(dict(v[3]).keys() == first.keys() and all(abs(w - first[k]) < 1e-4 for k, w in v[3]) for v in group):
            continue
        mean = {}
        for v in group:
            for k, w in v[3]:
                mean[k] = mean.get(k, 0.) + w / len(group)
        top = sorted(mean.items(), key=lambda x: -x[1])[:4]
        total = sum(w for _, w in top)
        for v in group:
            v[3] = [(k, w / total) for k, w in top]
        changed += len(group)
    return changed


def battle_rig(profile, vertices, replace):
    """The second rig: the same mesh on the figure the game uses in fights.

    Each of that figure's parts follows one of the exploration parts, perhaps stretched along the bone. A part that
    exploration does not have, such as a foot or a hand, takes its share of the part it is on, past the joint at
    `split`. `side` is how much further the share reaches to the side of the bone, as it must for toes.
    """
    fight, units = profile['battle'], profile['units_per_metre']
    names = [p['name'] for p in profile['parts']]
    parts = {p['name']: k for k, p in enumerate(fight['parts'])}
    inward = [to_part(p, units) for p in profile['parts']]
    main, extra, fits = {}, {}, []
    for k, p in enumerate(fight['parts']):
        if p.get('held'):
            fits.append([[0.] * 4] * 3)
            continue
        source = names.index(p['follows'])
        on = fight['parts'][parts[p.get('on', p['name'])]]
        stretch = [[on.get('stretch', 1.) if i == j == 0 else float(i == j) for j in range(3)] + [0.] for i in range(3)]
        place = on['bind']
        fits.append([[x / units for x in row] for row in mul(place, mul(stretch, inward[source]))])
        if 'split' in p:
            extra[source] = k, p['split']
        else:
            need(source not in main, f'Two battle parts follow {p["follows"]}.')
            main[source] = k
    rows = []
    for at, _, _, links, *_ in vertices:
        found = {}
        for k, w in links:
            need(k in main, f'No battle part follows {names[k]}.')
            share = 0.
            if k in extra:
                other, split = extra[k]
                x, y, _ = apply(inward[k], at)
                share = smooth((x - split['at'][0] + split.get('side', .6) * max(0., y - split['soft'])) / (2 * split['soft']) + .5)
                found[other] = found.get(other, 0.) + w * share
            found[main[k]] = found.get(main[k], 0.) + w * (1 - share)
        top = sorted(((k, w) for k, w in found.items() if w > 1e-4), key=lambda x: -x[1])[:4]
        total = sum(w for _, w in top)
        top = [(k, w / total) for k, w in top] + [(top[0][0], 0.)] * (4 - len(top))
        rows.append(struct.pack('<4B4f', *[k for k, _ in top], *[w for _, w in top]))
    polys = [(h, r, g, b, k) for k, p in enumerate(fight['parts']) for h, r, g, b in p['polys']]
    marks = [(v, k) for k, p in enumerate(fight['parts']) for v in p['verts']]
    need(len(polys) <= 5120 and len(marks) <= 5120, 'The battle figure in the profile is too large.')
    out = [BATTLE.pack(len(parts), len(fight['joints']), len(polys), len(marks))]
    for p, fit in zip(fight['parts'], fits):
        inner = fit if p.get('held') else to_part(p, units)     # all zero: held
        out.append(struct.pack('<I24f', not p.get('held') and p['follows'] in replace, *[x for m in (fit, inner) for row in m for x in row]))
    for j in fight['joints']:
        out.append(struct.pack('<I7f', parts[j['a']] | parts[j['b']] << 8, *j['pa'], *j['pb'], j['tolerance']))
    out += [struct.pack('<I4B', *p) for p in polys] + [struct.pack('<2I', *m) for m in marks]
    return out + rows


def build(profile, glb, replace=None, light=None, legacy=False, roundness=1., atlas=ATLAS, version=3):
    """The bytes of eon_body.rig, and notes for the artist.

    version 3 has a second rig for fights if the profile does, and is written as 2 if not. 2 has textures and shine.
    1, or legacy, has colours by vertex. roundness is how well bent joints keep their width.
    """
    need(version in (1, 2, 3), 'The format must be 1, 2 or 3.')
    need(0 <= roundness <= 1, 'Roundness must be between 0 and 1.')
    profile = load_profile(profile)
    version = 1 if legacy else min(version, 3 if profile.get('battle') else 2)
    legacy = version == 1
    try:
        model = Model(*read_glb(glb), profile)
    except (KeyError, IndexError, TypeError, AttributeError, struct.error) as error:
        raise RigError(f'The GLB is damaged or unusual ({type(error).__name__}: {error}).') from error
    names, units = model.names, profile['units_per_metre']
    need(model.triangles, 'The GLB has no mesh.')
    need(len(model.vertices) <= LIMIT and len(model.triangles) <= LIMIT,
         f'The model has {len(model.vertices)} vertices and {len(model.triangles)} triangles. The limit is {LIMIT} of each.')
    sheets = sorted(model.sheets.values(), key=lambda x: x['index'])
    for sheet in sheets:
        need(all(math.isfinite(x) for x in sheet['box']), 'A texture has no UVs.')
    sheets = Atlas(sheets, atlas) if sheets else None
    if sheets and sheets.note:
        model.notes.append(sheets.note)
    welded = weld(model.vertices)
    if welded:
        model.notes.append(f'{welded} points that touch had different weights. They now share the mean.')
    if sheets and legacy:
        model.notes.append('Image textures become one colour per vertex. Fine detail needs more vertices.')
    surfaces = []
    for v in model.vertices:
        k, uv, gloss = v[4]
        u, t, mean = sheets.at(k, uv) if k is not None else (UV_NONE, UV_NONE, None)
        surfaces.append(struct.pack('<2H4B', u, t, *[round(255 * min(max(c, 0.), 1.)) for c in v[2]], gloss))
        if mean:
            v[2] = [a * b for a, b in zip(v[2], mean)]
    used = {k for v in model.vertices for k, _ in v[3]}
    for k in used:
        # Bones may have any roll. Only where they start matters.
        part, origin = profile['parts'][k], model.origins.get(k)
        need(origin is not None, f'The armature has no bone named {part["name"]}.')
        gap = math.dist(origin, [part['bind'][i][3] / units for i in range(3)])
        need(gap <= .02, f'{part["name"]} starts {gap * 100:.1f} cm away from the template. Keep the armature, its rest pose and scale.')
    if replace is None:
        replace = {names[max(v[3], key=lambda x: x[1])[0]] for v in model.vertices}
    need(replace and set(replace) <= set(names), f'Choose parts from {", ".join(names)}.')
    light = light or profile.get('light') or LIGHT
    polys = [(h, r, g, b, k) for k, p in enumerate(profile['parts']) for h, r, g, b in p['polys']]
    marks = [(v, k) for k, p in enumerate(profile['parts']) for v in p['verts']]
    out = [HEADER.pack(b'RMR%d' % version, len(names), len(profile['joints']), len(polys), len(marks), len(model.vertices), len(model.triangles),
                       *unit(light['direction']), light['ambient'], light['diffuse'])]
    for p in profile['parts']:
        out.append(struct.pack('<I12f', p['name'] in replace, *[x for row in to_part(p, units) for x in row]))
    for j in profile['joints']:
        out.append(struct.pack('<I7f', names.index(j['a']) | names.index(j['b']) << 8, *j['pa'], *j['pb'], j['tolerance']))
    out += [struct.pack('<I4B', *p) for p in polys] + [struct.pack('<2I', *m) for m in marks]
    for at, normal, colour, links, _ in model.vertices:
        links = links + [(links[0][0], 0.)] * (4 - len(links))
        out.append(struct.pack('<9f4B4f', *at, *normal, *colour, *[k for k, _ in links], *[w for _, w in links]))
    out += [struct.pack('<3If', *t) for t in model.triangles]
    if not legacy:
        out.append(EXTRA.pack(sheets.width if sheets else 0, sheets.height if sheets else 0, roundness, 0))
        out += surfaces + ([sheets.picture.tobytes()] if sheets else [])
    if version == 3:
        out += battle_rig(profile, model.vertices, replace)
    texture = f'{sheets.width} by {sheets.height}' if sheets and not legacy else None
    return b''.join(out), dict(format=f'RMR{version}', battle=version == 3, texture=texture, vertices=len(model.vertices), triangles=len(model.triangles), replaces=sorted(replace),
                               follows=sorted(names[k] for k in used), notes=sorted(set(model.notes)))


def check(raw):
    """Counts of a rig file whose size agrees with them."""
    need(len(raw) >= HEADER.size and raw[:4] in (b'RMR1', b'RMR2', b'RMR3'), 'This is not a rig file.')
    _, parts, joints, polys, marks, vertices, triangles, *_ = HEADER.unpack_from(raw)
    need(0 < parts <= 22 and joints <= 32 and 0 < polys <= 768 and 0 < marks <= 1024 and 0 < vertices <= LIMIT and 0 < triangles <= LIMIT,
         'The rig file is damaged.')
    size = HEADER.size + parts * 52 + joints * 32 + (polys + marks) * 8 + vertices * 56 + triangles * 16
    found = dict(parts=parts, joints=joints, vertices=vertices, triangles=triangles)
    if raw[:4] != b'RMR1':
        need(len(raw) >= size + EXTRA.size, 'The rig file is damaged.')
        width, height, roundness, _ = EXTRA.unpack_from(raw, size)
        need(width <= ATLAS and height <= ATLAS and bool(width) == bool(height) and 0 <= roundness <= 1, 'The rig file is damaged.')
        size += EXTRA.size + vertices * 8 + width * height * 3
        found['texture'] = (width, height)
    if raw[:4] == b'RMR3':
        need(len(raw) >= size + BATTLE.size, 'The rig file is damaged.')
        parts, joints, polys, marks = BATTLE.unpack_from(raw, size)
        need(0 < parts <= 22 and joints <= 32 and 0 < polys <= 5120 and 0 < marks <= 5120, 'The rig file is damaged.')
        size += BATTLE.size + parts * 100 + joints * 32 + (polys + marks) * 8 + vertices * 20
        found['battle'] = parts
    need(len(raw) == size, 'The rig file is damaged.')
    return found


# ---- an original mannequin on the profile's skeleton, as a GLB with an armature
def ring_tube(path, radii, weights, colours, around=16, flat=1.):
    """A closed tube through points. weights and colours are functions of the ring."""
    V, F, n = [], [], len(path)
    side = None
    for i, c in enumerate(path):
        d = unit(sub(path[min(i + 1, n - 1)], path[max(i - 1, 0)]))
        side = unit(cross(d, [0., 0., 1.] if side is None and abs(d[2]) < .9 else [1., 0., 0.] if side is None else cross(side, d)))
        up = cross(side, d)
        for k in range(around):
            a = 2 * math.pi * k / around
            o = [radii[i] * (math.cos(a) * s + flat * math.sin(a) * u) for s, u in zip(side, up)]
            V.append(([x + y for x, y in zip(c, o)], colours(i), weights(i)))
    for i in range(n - 1):
        for k in range(around):
            a, b = i * around + k, i * around + (k + 1) % around
            F += [(a, b, b + around), (a, b + around, a + around)]
    for end, ring in ((0, 0), (n - 1, (n - 1) * around)):
        V.append((list(path[end]), colours(end), weights(end)))
        for k in range(around):
            a, b = ring + k, ring + (k + 1) % around
            F.append((len(V) - 1, b, a) if end == 0 else (len(V) - 1, a, b))
    # all faces outward
    centre = [sum(v[0][k] for v in V) / len(V) for k in range(3)]
    volume = sum(sum(x * y for x, y in zip(sub(V[a][0], centre), cross(sub(V[b][0], centre), sub(V[c][0], centre)))) for a, b, c in F)
    return V, F if volume > 0 else [(a, c, b) for a, b, c in F]


def smooth(x):
    x = min(max(x, 0.), 1.)
    return x * x * (3 - 2 * x)


CHAINS = [('pelvis', 'torso'), ('torso', 'upper_arm_l', 'forearm_l'), ('torso', 'upper_arm_r', 'forearm_r'),
          ('pelvis', 'thigh_l', 'shin_l'), ('pelvis', 'thigh_r', 'shin_r')]


def mannequin(profile, chains=None, rigid=False):
    """Vertices, faces and weights in metres. Each limb is one closed skin that bends at its joints."""
    profile = load_profile(profile)
    units = profile['units_per_metre']
    parts = {p['name']: p for p in profile['parts']}
    V, F = [], []
    cream, band = (.62, .5, .36), (.16, .3, .42)
    for chain in chains or CHAINS:
        if any(n not in parts for n in chain):
            continue
        where = lambda n, key=None: [x / units for x in (apply(parts[n]['bind'], parts[n][key]) if key else [r[3] for r in parts[n]['bind']])]
        trunk = len(chain) == 2
        stops = [where(chain[0], 'tip'), where(chain[1], 'tip')] if trunk else [where(chain[1]), where(chain[2]), where(chain[2], 'tip')]
        width = parts[chain[1]].get('width', 80) / units
        last = parts[chain[-1]].get('width', 60) / units
        path, radii, mix = [], [], []
        if trunk:
            steps, mid = 18, where(chain[1])
            for i in range(steps + 1):
                t = i / steps
                path.append([a + (b - a) * t for a, b in zip(*stops)])
                radii.append(width * max(math.sin(math.pi * (.06 + .88 * t)) ** .45, .05) * (1 - .16 * math.sin(math.pi * t)))
                reach = sum((p - q) * (b - a) for p, q, a, b in zip(path[-1], mid, *stops)) / max(math.dist(*stops), 1e-6)
                s = smooth(.5 + reach / .24)
                mix.append({chain[0]: 1 - s, chain[1]: s})
        else:
            upper, lower = math.dist(stops[0], stops[1]), math.dist(stops[1], stops[2])
            reach = min(upper, lower) * .28
            # Each limb starts well inside the trunk, so the joint never opens.
            lift = .05 if chain[0] == 'pelvis' else -.01
            root = [stops[0][0] * .35, stops[0][1] + lift, stops[0][2]]
            inside, steps = math.dist(root, stops[0]), 34
            for i in range(steps + 1):
                d = -inside + (upper + lower + inside) * i / steps
                a, b, t = ((root, stops[0], 1 + d / inside) if d < 0 else (stops[0], stops[1], d / upper) if d <= upper
                           else (stops[1], stops[2], (d - upper) / lower))
                path.append([x + (y - x) * t for x, y in zip(a, b)])
                share = min(max(d / (upper + lower), 0.), 1.)
                tip = math.sqrt(max(1 - max(0., (share - .93) / .07) ** 2, .02))
                radii.append((width + (last - width) * share) * tip * (.75 if i == 0 else 1.) * (1 + .10 * math.exp(-((d - upper) / (.35 * reach)) ** 2)))
                bend, top = smooth(.5 + (d - upper) / (2 * reach)), smooth(.5 + d / (1.8 * width))
                mix.append({chain[0]: 1 - top, chain[1]: top * (1 - bend), chain[2]: top * bend})
            for _ in range(2):
                path[1:-1] = [[(a + 2 * b + c) / 4 for a, b, c in zip(*path[i - 1:i + 2])] for i in range(1, len(path) - 1)]
        if rigid:
            mix = [{max(m, key=m.get): 1.} for m in mix]
        near = [max(m.values()) < .97 for m in mix]
        v, f = ring_tube(path, radii, lambda i: mix[i], lambda i: band if near[i] else cream, 20, .68 if trunk else 1.)
        F += [tuple(len(V) + k for k in t) for t in f]
        V += v
        foot = parts[chain[-1]].get('foot')
        if foot and not trunk:
            heel, toe = where(chain[-1], 'tip'), [x / units for x in apply(parts[chain[-1]]['bind'], foot)]
            v, f = ring_tube([[a + (b - a) * t for a, b in zip(heel, toe)] for t in (-.25, -.15, 0, .25, .5, .75, .92, 1.)],
                             [last * r for r in (.2, .7, .95, 1., .95, .8, .5, .1)], lambda i: {chain[-1]: 1.}, lambda i: band, 16, .6)
            F += [tuple(len(V) + k for k in t) for t in f]
            V += v
    return V, F


def write_glb(profile, V, F, matrix=None):
    """A minimal GLB: one skinned mesh, one bone per part, all bones under one armature."""
    profile = load_profile(profile)
    names, units = [p['name'] for p in profile['parts']], profile['units_per_metre']
    normals = [[0.] * 3 for _ in V]
    for a, b, c in F:
        n = cross(sub(V[b][0], V[a][0]), sub(V[c][0], V[a][0]))
        for k in (a, b, c):
            normals[k] = [x + y for x, y in zip(normals[k], n)]
    blob, views, accessors = b'', [], []

    def put(rows, kind, component, limits=False):
        nonlocal blob
        raw = b''.join(struct.pack(f'<{len(r)}{COMPONENT[component]}', *r) for r in rows)
        views.append(dict(buffer=0, byteOffset=len(blob), byteLength=len(raw)))
        accessors.append(dict(bufferView=len(views) - 1, componentType=component, count=len(rows), type=kind))
        if limits:
            accessors[-1].update(min=[min(r[k] for r in rows) for k in range(3)], max=[max(r[k] for r in rows) for k in range(3)])
        blob += raw + b'\0' * (-len(raw) % 4)
        return len(accessors) - 1
    links = []
    for _, _, weights in V:
        top = sorted(((names.index(n), w) for n, w in weights.items() if w > 1e-4), key=lambda x: -x[1])[:4]
        total = sum(w for _, w in top)
        links.append(([k for k, _ in top] + [0] * (4 - len(top)), [w / total for _, w in top] + [0.] * (4 - len(top))))
    origin = [[p['bind'][i][3] / units for i in range(3)] for p in profile['parts']]
    attributes = dict(POSITION=put([v[0] for v in V], 'VEC3', 5126, True), NORMAL=put([unit(n) for n in normals], 'VEC3', 5126),
                      COLOR_0=put([v[1] for v in V], 'VEC3', 5126), JOINTS_0=put([x[0] for x in links], 'VEC4', 5121),
                      WEIGHTS_0=put([x[1] for x in links], 'VEC4', 5126))
    inverse = put([(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -o[0], -o[1], -o[2], 1) for o in origin], 'MAT4', 5126)
    nodes = [dict(name='body', mesh=0, skin=0), dict(name='armature', children=[])]
    above = {}
    for chain in CHAINS + [('torso', 'head')]:
        for a, b in zip(chain, chain[1:]):
            if a in names and b in names:
                above.setdefault(names.index(b), names.index(a))
    for k, name in enumerate(names):
        up = above.get(k)
        nodes.append(dict(name=name, translation=sub(origin[k], origin[up]) if up is not None else origin[k]))
    for k in range(len(names)):
        nodes[2 + above[k] if k in above else 1].setdefault('children', []).append(2 + k)
    if matrix:
        nodes[1].update(matrix)
    doc = dict(asset=dict(version='2.0', generator='Granstream Saga Reforged'), scene=0, scenes=[dict(nodes=[0, 1])], nodes=nodes,
               meshes=[dict(name='body', primitives=[dict(attributes=attributes, indices=put([(k,) for t in F for k in t], 'SCALAR', 5125), material=0)])],
               skins=[dict(joints=[2 + k for k in range(len(names))], inverseBindMatrices=inverse, skeleton=1)],
               materials=[dict(name='body', pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, 1], metallicFactor=0))],
               bufferViews=views, accessors=accessors, buffers=[dict(byteLength=len(blob))])
    text = json.dumps(doc, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    return (struct.pack('<4s2I', b'glTF', 2, 28 + len(text) + len(blob)) + struct.pack('<2I', len(text), 0x4E4F534A) + text
            + struct.pack('<2I', len(blob), 0x004E4942) + blob)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('template')
    one.add_argument('profile', type=Path)
    one.add_argument('glb', type=Path)
    one.add_argument('--limb', help='Only this limb, named by its last part, such as forearm_l.')
    two = commands.add_parser('build')
    for name in ('profile', 'glb', 'rig'):
        two.add_argument(name, type=Path)
    two.add_argument('--replace', help='Original parts to hide. Default: every part with geometry of its own.')
    two.add_argument('--format', type=int, choices=(1, 2, 3), default=3, help='For older cores: 2 has no battles, 1 no textures either.')
    two.add_argument('--legacy', action='store_true', help='The same as --format 1.')
    two.add_argument('--roundness', type=float, default=1., help='How well bent joints keep their width, 0 to 1. Default: 1.')
    two.add_argument('--atlas', type=int, choices=(256, 512, 1024, 2048), default=ATLAS, help='Largest texture. Default: 2048.')
    commands.add_parser('check').add_argument('rig', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'template':
            chains = [c for c in CHAINS if args.limb in (None, c[-1])]
            need(chains, 'No such limb.')
            args.glb.write_bytes(write_glb(args.profile, *mannequin(args.profile, chains)))
            print('Wrote', args.glb)
        elif args.command == 'check':
            print(check(args.rig.read_bytes()))
        else:
            raw, report = build(args.profile, args.glb, set(args.replace.split(',')) if args.replace else None,
                                legacy=args.legacy, version=args.format, roundness=args.roundness, atlas=args.atlas)
            args.rig.write_bytes(raw)
            print(json.dumps(report, indent=1))
    except (RigError, OSError, json.JSONDecodeError) as error:
        raise SystemExit(f'Error: {error}')


if __name__ == '__main__':
    main()
