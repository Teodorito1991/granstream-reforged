"""Unit and headless Blender 4.5 end-to-end tests for tools/mesh_prep."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.mesh_prep import find_blender
from tools.mesh_prep.__main__ import cleanup_file, generate_satchel, inspect_file, main as cli_main
from tools.mesh_prep.budget import evaluate_budget


class BudgetPolicyTests(unittest.TestCase):
    def test_character_budget_thresholds(self):
        self.assertEqual(evaluate_budget(12_000, 'character')['status'], 'under_target')
        r_ok = evaluate_budget(20_000, 'character')
        self.assertEqual(r_ok['status'], 'in_target')
        self.assertTrue(r_ok['within_hard_max'])
        self.assertEqual(r_ok['pct_of_character_target'], 80.0)
        self.assertEqual(r_ok['pct_of_character_max'], 50.0)

        r_warn = evaluate_budget(32_000, 'character')
        self.assertEqual(r_warn['status'], 'over_target')
        self.assertTrue(r_warn['within_hard_max'])

        r_fail = evaluate_budget(40_001, 'character')
        self.assertEqual(r_fail['status'], 'over_max')
        self.assertFalse(r_fail['within_hard_max'])

    def test_accessory_sub_budget(self):
        r = evaluate_budget(3_000, 'accessory')
        self.assertEqual(r['status'], 'in_target')
        self.assertEqual(r['pct_of_character_target'], 12.0)
        self.assertEqual(evaluate_budget(7_500, 'accessory')['status'], 'over_max')


class BlenderEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blender = find_blender()
        if not cls.blender:
            raise unittest.SkipTest('Blender executable not installed locally.')

    def test_copper_satchel_cleanup_preserves_uvs_colors_materials_and_hits_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_glb = root / 'lark_copper_satchel_raw.glb'
            clean_glb = root / 'lark_copper_satchel_clean.glb'
            report_json = root / 'satchel_report.json'

            generate_satchel(raw_glb, skinned=False, blender_exe=self.blender)
            raw_bytes_before = raw_glb.read_bytes()

            rep = cleanup_file(
                raw_glb, clean_glb, role='accessory', target_tris=3000,
                weld=1e-5, remove_degenerate=True, blender_exe=self.blender, report_out=report_json,
            )
            self.assertEqual(rep['status'], 'ok')
            self.assertTrue(clean_glb.is_file())
            self.assertTrue(report_json.is_file())
            # Source file must remain completely untouched
            self.assertEqual(raw_glb.read_bytes(), raw_bytes_before)

            b_tris = rep['before']['total_triangles']
            a_tris = rep['after']['total_triangles']
            self.assertGreater(b_tris, 6000)
            self.assertLessEqual(a_tris, 4000)
            self.assertEqual(rep['after']['budget']['status'], 'in_target')
            self.assertTrue(rep['after']['budget']['within_hard_max'])

            # Preservation flags and re-import check on exported GLB
            self.assertTrue(all(rep['preservation'].values()))
            reimport = inspect_file(clean_glb, role='accessory', blender_exe=self.blender)
            self.assertEqual(reimport['before']['mesh_count'], 1)
            m_after = reimport['before']['meshes'][0]
            self.assertEqual(m_after['uv_layers'], ['UVMap'])
            self.assertGreaterEqual(len(m_after['color_attributes']), 1)
            self.assertEqual(m_after['material_slots'], ['Leather_Body', 'Copper_Hardware', 'Strap_Trim'])
            self.assertEqual(m_after['degenerate_faces'], 0)
            self.assertTrue(m_after['finite_vertices'])

    def test_skinned_mesh_refuses_unsafe_topology_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skinned_blend = root / 'lark_satchel_skinned.blend'
            out_blend = root / 'lark_satchel_skinned_clean.blend'

            generate_satchel(skinned_blend, skinned=True, blender_exe=self.blender)
            rep = inspect_file(skinned_blend, role='accessory', blender_exe=self.blender)
            self.assertTrue(rep['before']['any_skinned'])
            m0 = rep['before']['meshes'][0]
            self.assertEqual(set(m0['vertex_groups']), {'Spine_Attach', 'Satchel_Swing'})
            self.assertGreater(m0['weighted_vertices'], 0)

            # Cleanup with topology edits must be refused with exit code 2 and no output written
            cln = cleanup_file(skinned_blend, out_blend, role='accessory', target_tris=2500, blender_exe=self.blender)
            self.assertEqual(cln['status'], 'refused_unsafe_skinned')
            self.assertEqual(len(cln['refused_operations']), 1)
            self.assertEqual(cln['refused_operations'][0]['reason'], 'skin_weights_protected')
            self.assertFalse(out_blend.exists())

            # CLI returns exit code 2 on refusal
            self.assertEqual(cli_main(['--blender', str(self.blender), 'cleanup', str(skinned_blend), str(out_blend), '--target-tris', '2500']), 2)

    def test_glb_armature_controls_excluded(self):
        import json
        import runpy
        from tools import rig_import
        fixture = runpy.run_path(str(ROOT / 'tests' / 'synthetic_rig.py'))
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp) / 'profile.json'
            profile.write_text(json.dumps(fixture['profile']()))
            vertices, faces = rig_import.mannequin(profile, [fixture['NAMES']])
            glb = Path(tmp) / 'rigged.glb'
            glb.write_bytes(rig_import.write_glb(profile, vertices, faces))
            result = inspect_file(glb, role='character', blender_exe=self.blender)
            self.assertEqual(result['before']['total_triangles'], len(faces))

    def test_refuses_in_place_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'prop.glb'
            f.write_bytes(b'dummy')
            with self.assertRaisesRegex(ValueError, 'in-place'):
                cleanup_file(f, f, blender_exe=self.blender)


if __name__ == '__main__':
    unittest.main()
