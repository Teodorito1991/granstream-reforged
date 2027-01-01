"""Headless Blender 4.5 worker for non-destructive mesh inspection, cleanup, and budget reporting.

Invoked via:
    blender --background --factory-startup --python tools/mesh_prep/blender_worker.py -- <args>
"""
import argparse
import json
import math
from pathlib import Path
import sys
import time

import bpy
import bmesh
from mathutils import Vector

SUPPORTED_IO = {'.glb', '.gltf', '.blend', '.fbx', '.obj'}
BUDGET_PROFILES = {
    'character': dict(target_min=15_000, target_max=25_000, hard_max=40_000),
    'accessory': dict(target_min=1_500, target_max=4_000, hard_max=6_000),
}


def eval_budget(triangles, role):
    b = BUDGET_PROFILES[role]
    tris = int(triangles)
    if tris < b['target_min']:
        status = 'under_target'
    elif tris <= b['target_max']:
        status = 'in_target'
    elif tris <= b['hard_max']:
        status = 'over_target'
    else:
        status = 'over_max'
    char = BUDGET_PROFILES['character']
    return dict(
        role=role,
        triangles=tris,
        target_min=b['target_min'],
        target_max=b['target_max'],
        hard_max=b['hard_max'],
        status=status,
        within_hard_max=tris <= b['hard_max'],
        pct_of_character_target=round((tris / char['target_max']) * 100.0, 2),
        pct_of_character_max=round((tris / char['hard_max']) * 100.0, 2),
    )


def load_scene(src):
    ext = src.suffix.lower()
    if ext not in SUPPORTED_IO:
        raise ValueError(f'Unsupported mesh format: {ext}')
    if ext == '.blend':
        bpy.ops.wm.open_mainfile(filepath=str(src))
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=str(src))
    elif ext == '.fbx':
        bpy.ops.import_scene.fbx(filepath=str(src))
    elif ext == '.obj':
        bpy.ops.wm.obj_import(filepath=str(src))


def export_scene(dst):
    ext = dst.suffix.lower()
    if ext not in SUPPORTED_IO:
        raise ValueError(f'Unsupported export format: {ext}')
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + '.partial' + dst.suffix)
    try:
        if ext == '.blend':
            bpy.ops.wm.save_as_mainfile(filepath=str(tmp))
        elif ext in ('.glb', '.gltf'):
            bpy.ops.export_scene.gltf(
                filepath=str(tmp),
                export_format='GLB' if ext == '.glb' else 'GLTF_SEPARATE',
                export_texcoords=True,
                export_normals=True,
                export_materials='EXPORT',
                export_all_vertex_colors=True,
                export_active_vertex_color_when_no_material=True,
                export_skins=True,
            )
        elif ext == '.fbx':
            bpy.ops.export_scene.fbx(filepath=str(tmp), path_mode='COPY', embed_textures=True, add_leaf_bones=False)
        elif ext == '.obj':
            bpy.ops.wm.obj_export(filepath=str(tmp), export_materials=True, export_uv=True, export_colors=True)
        tmp.replace(dst)
    finally:
        if tmp.exists():
            tmp.unlink()


def inspect_mesh(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    degenerate = sum(1 for f in bm.faces if f.calc_area() < 1e-10)
    loose_verts = sum(1 for v in bm.verts if len(v.link_edges) == 0)
    bm.free()

    vg_names = [vg.name for vg in obj.vertex_groups]
    weighted_verts = sum(1 for v in mesh.vertices if len(v.groups) > 0)
    armature_mods = [mod.name for mod in obj.modifiers if mod.type == 'ARMATURE']
    has_skin = bool(vg_names or weighted_verts or armature_mods)

    uv_names = [uv.name for uv in mesh.uv_layers]
    color_names = [ca.name for ca in mesh.color_attributes]
    mat_names = [slot.material.name if slot.material else None for slot in obj.material_slots]
    finite = all(all(math.isfinite(c) for c in v.co) for v in mesh.vertices)

    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    if corners:
        dims = [
            round(max(c[i] for c in corners) - min(c[i] for c in corners), 4)
            for i in range(3)
        ]
    else:
        dims = [0.0, 0.0, 0.0]

    return dict(
        name=obj.name,
        vertices=len(mesh.vertices),
        faces=len(mesh.polygons),
        triangles=len(mesh.loop_triangles),
        uv_layers=uv_names,
        color_attributes=color_names,
        material_slots=mat_names,
        non_manifold_edges=non_manifold,
        boundary_edges=boundary,
        degenerate_faces=degenerate,
        loose_vertices=loose_verts,
        finite_vertices=finite,
        dimensions_m=dims,
        has_skin_weights=has_skin,
        vertex_groups=vg_names,
        weighted_vertices=weighted_verts,
        armature_modifiers=armature_mods,
    )


def asset_meshes():
    # Blender creates hidden control shapes while importing a GLB armature.
    objects = bpy.context.scene.objects
    shapes = {bone.custom_shape for obj in objects if obj.type == 'ARMATURE' and obj.pose
              for bone in obj.pose.bones if bone.custom_shape}
    return sorted((obj for obj in objects if obj.type == 'MESH'
                   and not (obj in shapes and not obj.visible_get() and
                            any(c.name.startswith('glTF_not_exported') for c in obj.users_collection))),
                  key=lambda obj: obj.name)


def inspect_scene(role):
    meshes = [inspect_mesh(o) for o in asset_meshes()]
    total_tris = sum(m['triangles'] for m in meshes)
    total_verts = sum(m['vertices'] for m in meshes)
    return dict(
        mesh_count=len(meshes),
        total_vertices=total_verts,
        total_triangles=total_tris,
        any_skinned=any(m['has_skin_weights'] for m in meshes),
        budget=eval_budget(total_tris, role),
        meshes=meshes,
    )


def apply_safe_cleanup(obj, weld_dist, remove_degenerate, target_tris):
    """Apply non-destructive cleanup passes to an unskinned mesh while preserving UVs, colors, and materials."""
    actions = []
    mesh = obj.data

    if weld_dist > 0.0 or remove_degenerate:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        if weld_dist > 0.0:
            before_v = len(bm.verts)
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=weld_dist)
            welded = before_v - len(bm.verts)
            actions.append(dict(op='weld_duplicates', dist=weld_dist, removed_vertices=welded))
        if remove_degenerate:
            before_f = len(bm.faces)
            bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])
            removed_f = before_f - len(bm.faces)
            actions.append(dict(op='remove_degenerate', removed_faces=removed_f))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

    if target_tris and target_tris > 0:
        mesh.calc_loop_triangles()
        cur_tris = len(mesh.loop_triangles)
        if cur_tris > target_tris:
            ratio = max(0.05, min(1.0, float(target_tris) / float(cur_tris)))
            mod = obj.modifiers.new(name='ReforgedDecimate', type='DECIMATE')
            mod.decimate_type = 'COLLAPSE'
            mod.ratio = ratio
            mod.use_collapse_triangulate = True
            # Preserve UV seams and material slot boundaries
            mod.delimit = {'UV', 'MATERIAL'}
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
            mesh.calc_loop_triangles()
            actions.append(dict(
                op='decimate_collapse',
                ratio=round(ratio, 4),
                before_triangles=cur_tris,
                after_triangles=len(mesh.loop_triangles),
            ))
    return actions


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('report', 'cleanup'))
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--output', type=Path, default=None)
    parser.add_argument('--report', required=True, type=Path)
    parser.add_argument('--role', choices=('character', 'accessory'), default='accessory')
    parser.add_argument('--weld', type=float, default=1e-5)
    parser.add_argument('--remove-degenerate', action='store_true')
    parser.add_argument('--target-tris', type=int, default=0)
    args = parser.parse_args(argv)

    t0 = time.monotonic()
    src = args.input.resolve(strict=True)
    if args.command == 'cleanup':
        if not args.output:
            raise ValueError('--output is required for cleanup.')
        dst = args.output.resolve()
        if dst == src:
            raise ValueError('Refusing destructive in-place overwrite: --output must differ from --input.')

    load_scene(src)
    before = inspect_scene(args.role)
    refused = []
    operations = []
    preservation = dict(uv_layers_preserved=True, color_attributes_preserved=True, material_slots_preserved=True)

    if args.command == 'cleanup':
        mesh_objs = asset_meshes()
        requested_topo = (args.weld > 0.0) or args.remove_degenerate or (args.target_tris > 0)
        # Check skin weights across all meshes BEFORE performing any edit
        for obj, info in zip(mesh_objs, before['meshes']):
            if info['has_skin_weights'] and requested_topo:
                refused.append(dict(
                    mesh=obj.name,
                    reason='skin_weights_protected',
                    detail=(
                        f"Refused topology-changing cleanup on skinned mesh '{obj.name}' "
                        f"({len(info['vertex_groups'])} vertex group(s), {info['weighted_vertices']} weighted vertices)."
                    ),
                ))

        if refused:
            report = dict(
                schema_version=1,
                command='cleanup',
                status='refused_unsafe_skinned',
                blender_version=bpy.app.version_string,
                source_name=src.name,
                output_name=args.output.name,
                elapsed_seconds=round(time.monotonic() - t0, 3),
                before=before,
                after=before,
                refused_operations=refused,
                operations=[],
                preservation=preservation,
            )
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
            sys.exit(2)

        # Distribute target_tris proportionally across meshes if multiple exist
        total_before = max(1, before['total_triangles'])
        for obj, info in zip(mesh_objs, before['meshes']):
            per_mesh_target = 0
            if args.target_tris > 0 and before['total_triangles'] > args.target_tris:
                per_mesh_target = max(16, int(round(args.target_tris * (info['triangles'] / total_before))))
            ops = apply_safe_cleanup(obj, args.weld, args.remove_degenerate, per_mesh_target)
            operations.append(dict(mesh=obj.name, actions=ops))

        after = inspect_scene(args.role)
        # Verify UVs, color attributes, and material slots were 100% preserved
        for b_m, a_m in zip(before['meshes'], after['meshes']):
            if b_m['uv_layers'] != a_m['uv_layers']:
                preservation['uv_layers_preserved'] = False
            if b_m['color_attributes'] != a_m['color_attributes']:
                preservation['color_attributes_preserved'] = False
            if b_m['material_slots'] != a_m['material_slots']:
                preservation['material_slots_preserved'] = False

        if not all(preservation.values()):
            raise RuntimeError(f'Attribute preservation check failed: {preservation}')

        export_scene(dst)
        status = 'ok'
    else:
        after = before
        status = 'ok'

    report = dict(
        schema_version=1,
        command=args.command,
        status=status,
        blender_version=bpy.app.version_string,
        source_name=src.name,
        output_name=args.output.name if args.output else None,
        elapsed_seconds=round(time.monotonic() - t0, 3),
        before=before,
        after=after,
        refused_operations=refused,
        operations=operations,
        preservation=preservation,
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
