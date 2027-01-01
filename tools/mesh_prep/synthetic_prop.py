"""Procedural Blender 4.5 generator for Lark's original synthetic copper courier satchel.

Creates a fresh, 100% original synthetic accessory prop with:
- Three material slots: Leather_Body, Copper_Hardware, Strap_Trim
- UV map ('UVMap') across all faces
- Vertex color attribute ('Satchel_Wear', BYTE_COLOR on CORNER)
- Intentionally dense subdivision (~14-18k tris) plus a few duplicate vertices and degenerate slivers
  so mesh_prep cleanup and decimation can be measured end-to-end.
- Optional --skinned mode that attaches an Armature and vertex weights to test skin-weight protection.
"""
import argparse
import math
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector


def _make_material(name, base_color, metallic=0.0, roughness=0.6):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (*base_color, 1.0)
        bsdf.inputs['Metallic'].default_value = metallic
        bsdf.inputs['Roughness'].default_value = roughness
    return mat


def build_copper_satchel(skinned=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mat_leather = _make_material('Leather_Body', (0.28, 0.16, 0.09), metallic=0.0, roughness=0.72)
    mat_copper = _make_material('Copper_Hardware', (0.76, 0.41, 0.22), metallic=0.92, roughness=0.28)
    mat_strap = _make_material('Strap_Trim', (0.20, 0.12, 0.07), metallic=0.05, roughness=0.65)

    bm = bmesh.new()

    # 1. Satchel body (beveled/subdivided pouch) -> material 0 (Leather_Body)
    res_body = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Scale(0.32, 4, (1, 0, 0)) @ Matrix.Scale(0.11, 4, (0, 1, 0)) @ Matrix.Scale(0.26, 4, (0, 0, 1)) @ Matrix.Translation((0, 0, 0.13)))
    body_verts = res_body['verts']
    body_edges = list({e for v in body_verts for e in v.link_edges})
    bmesh.ops.subdivide_edges(bm, edges=body_edges, cuts=20, use_grid_fill=True)

    # 2. Overhanging front flap -> material 0 (Leather_Body)
    res_flap = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, -0.045, 0.21)) @ Matrix.Scale(0.33, 4, (1, 0, 0)) @ Matrix.Scale(0.035, 4, (0, 1, 0)) @ Matrix.Scale(0.15, 4, (0, 0, 1)))
    flap_edges = list({e for v in res_flap['verts'] for e in v.link_edges})
    bmesh.ops.subdivide_edges(bm, edges=flap_edges, cuts=12, use_grid_fill=True)

    # Mark all existing faces as Leather_Body (slot 0)
    for f in bm.faces:
        f.material_index = 0

    # 3. Two hammered copper buckles + central copper seal clasp -> material 1 (Copper_Hardware)
    copper_faces_before = set(bm.faces[:])
    for sx in (-0.095, 0.095):
        res_b = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((sx, -0.068, 0.15)) @ Matrix.Scale(0.042, 4, (1, 0, 0)) @ Matrix.Scale(0.018, 4, (0, 1, 0)) @ Matrix.Scale(0.052, 4, (0, 0, 1)))
        b_edges = list({e for v in res_b['verts'] for e in v.link_edges})
        bmesh.ops.subdivide_edges(bm, edges=b_edges, cuts=6, use_grid_fill=True)
    # Central copper courier emblem disc
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=32, radius1=0.032, radius2=0.030, depth=0.014,
        matrix=Matrix.Translation((0.0, -0.068, 0.205)) @ Matrix.Rotation(math.radians(90), 4, 'X'),
    )
    for f in bm.faces:
        if f not in copper_faces_before:
            f.material_index = 1

    # 4. Shoulder strap arch & side D-ring anchors -> material 2 (Strap_Trim)
    strap_faces_before = set(bm.faces[:])
    segments = 36
    ring_verts = []
    for i in range(segments + 1):
        ang = math.pi * (i / segments)
        x = math.cos(ang) * 0.175
        z = 0.22 + math.sin(ang) * 0.36
        v0 = bm.verts.new((x, -0.018, z))
        v1 = bm.verts.new((x, 0.018, z))
        v2 = bm.verts.new((x * 0.96, 0.018, z - 0.012))
        v3 = bm.verts.new((x * 0.96, -0.018, z - 0.012))
        ring_verts.append((v0, v1, v2, v3))
    for i in range(segments):
        a = ring_verts[i]
        b = ring_verts[i + 1]
        for k in range(4):
            nk = (k + 1) % 4
            bm.faces.new((a[k], a[nk], b[nk], b[k]))
    for f in bm.faces:
        if f not in strap_faces_before:
            f.material_index = 2

    # Add a few intentional duplicate vertices & degenerate zero-area slivers to test cleanup (unskinned only)
    if not skinned:
        for i in range(6):
            p = Vector((0.05 + i * 0.01, -0.06, 0.10))
            v1 = bm.verts.new(p)
            v2 = bm.verts.new(p + Vector((1e-7, 0.0, 0.0)))
            v3 = bm.verts.new(p + Vector((0.0, 0.0, 0.01)))
            f = bm.faces.new((v1, v2, v3))
            f.material_index = 0

    # Simple deterministic box-projected UVs
    uv_layer = bm.loops.layers.uv.new('UVMap')
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        u_i, v_i = (1, 2) if ax == 0 else ((0, 2) if ax == 1 else (0, 1))
        for loop in f.loops:
            co = loop.vert.co
            loop[uv_layer].uv = (co[u_i] * 2.0 + 0.5, co[v_i] * 2.0 + 0.5)

    mesh = bpy.data.meshes.new('Lark_Copper_Satchel_Mesh')
    bm.to_mesh(mesh)
    bm.free()

    mesh.materials.append(mat_leather)
    mesh.materials.append(mat_copper)
    mesh.materials.append(mat_strap)

    # Add explicit vertex color attribute ('Satchel_Wear') for patina/wear preservation tests
    col_attr = mesh.color_attributes.new(name='Satchel_Wear', type='BYTE_COLOR', domain='CORNER')
    for poly in mesh.polygons:
        tint = (0.85, 0.72, 0.58, 1.0) if poly.material_index == 1 else (0.95, 0.90, 0.85, 1.0)
        for li in poly.loop_indices:
            col_attr.data[li].color = tint

    obj = bpy.data.objects.new('Lark_Copper_Satchel', mesh)
    bpy.context.collection.objects.link(obj)

    if skinned:
        arm_data = bpy.data.armatures.new('Lark_Satchel_Rig')
        arm_obj = bpy.data.objects.new('Lark_Satchel_Armature', arm_data)
        bpy.context.collection.objects.link(arm_obj)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode='EDIT')
        b_root = arm_data.edit_bones.new('Spine_Attach')
        b_root.head = (0, 0, 0.25)
        b_root.tail = (0, 0, 0.45)
        b_swing = arm_data.edit_bones.new('Satchel_Swing')
        b_swing.head = (0, 0, 0.25)
        b_swing.tail = (0, 0, 0.05)
        b_swing.parent = b_root
        bpy.ops.object.mode_set(mode='OBJECT')

        vg_root = obj.vertex_groups.new(name='Spine_Attach')
        vg_swing = obj.vertex_groups.new(name='Satchel_Swing')
        for v in mesh.vertices:
            if v.co.z >= 0.24:
                vg_root.add([v.index], 1.0, 'REPLACE')
            else:
                vg_swing.add([v.index], 0.8, 'REPLACE')
                vg_root.add([v.index], 0.2, 'REPLACE')
        mod = obj.modifiers.new(name='Armature', type='ARMATURE')
        mod.object = arm_obj

    return obj


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--skinned', action='store_true')
    args = parser.parse_args(argv)

    build_copper_satchel(skinned=args.skinned)
    dst = args.output.resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.suffix.lower() == '.blend':
        bpy.ops.wm.save_as_mainfile(filepath=str(dst))
    else:
        bpy.ops.export_scene.gltf(
            filepath=str(dst),
            export_format='GLB',
            export_texcoords=True,
            export_normals=True,
            export_materials='EXPORT',
            export_all_vertex_colors=True,
            export_active_vertex_color_when_no_material=True,
            export_skins=True,
        )


if __name__ == '__main__':
    main()
