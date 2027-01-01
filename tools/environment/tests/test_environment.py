"""Comprehensive synthetic-fixture tests for tools/environment."""
import json
import math
from pathlib import Path
import sys
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.environment import ENV_PACK_MARK
from tools.environment.__main__ import main as cli_main
from tools.environment.enhance import enhance_environment_2x
from tools.environment.inventory import analyze_seams, build_inventory
from tools.environment.staging import _safe_target_path, rollback_staging, stage_environment


def make_seamless_tile(w=64, h=64, seed=0):
    """Generate a periodic, textured opaque environment tile (stone/foliage-like)."""
    img = Image.new('RGB', (w, h))
    px = img.load()
    for y in range(h):
        ty = 2.0 * math.pi * y / h
        for x in range(w):
            tx = 2.0 * math.pi * x / w
            wave = (
                math.sin(tx * 2 + seed) * 32
                + math.cos(ty * 3 - seed) * 28
                + math.sin((tx + ty) * 4) * 22
                + math.cos((tx - ty * 2) * 5) * 16
            )
            grain = ((x * 37 + y * 53 + seed * 17) % 29) - 14
            r = max(20, min(235, int(115 + wave + grain)))
            g = max(20, min(235, int(105 + wave * 0.85 - grain * 0.6)))
            b = max(20, min(235, int(88 + wave * 0.6 + grain * 0.4)))
            px[x, y] = (r, g, b)
    return img


def make_non_seamless_panel(w=64, h=64):
    """Generate an opaque textured panel with intentionally different left/right and top/bottom edges."""
    img = Image.new('RGB', (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            grain = ((x * 19 + y * 41) % 37) - 18
            r = max(10, min(245, int(40 + (x / w) * 170 + grain)))
            g = max(10, min(245, int(55 + (y / h) * 150 - grain * 0.5)))
            b = max(10, min(245, int(90 + ((x + y) % 23) * 3)))
            px[x, y] = (r, g, b)
    return img


def make_sprite_cutout(w=64, h=64):
    """Generate an RGBA sprite with transparent border and opaque interior."""
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    px = img.load()
    for y in range(12, h - 12):
        for x in range(16, w - 16):
            px[x, y] = (180, 90 + (y % 40), 70 + (x % 30), 255)
    return img


def make_semi_transparent(w=64, h=64):
    """Generate a PS1 semi-transparent texture (alpha=127)."""
    img = make_seamless_tile(w, h).convert('RGBA')
    img.putalpha(127)
    return img


def make_font_sheet(w=128, h=64):
    """Generate a monochrome bi-level bitmap font sheet."""
    img = Image.new('RGB', (w, h), (0, 0, 0))
    px = img.load()
    for gy in range(0, h, 8):
        for gx in range(0, w, 8):
            for dy in range(1, 7):
                px[gx + 2, gy + dy] = (255, 255, 255)
                if dy in (1, 3, 6):
                    for dx in range(2, 6):
                        px[gx + dx, gy + dy] = (255, 255, 255)
    return img


def make_ui_frame(w=64, h=64):
    """Generate a UI dialog box with a uniform border and flat gradient interior."""
    img = Image.new('RGB', (w, h), (20, 40, 80))
    px = img.load()
    for y in range(h):
        for x in range(w):
            if x < 2 or x >= w - 2 or y < 2 or y >= h - 2:
                px[x, y] = (240, 220, 140)
            else:
                px[x, y] = (20, 40 + (y // 4), 80 + (y // 3))
    return img


class EnvironmentInventoryTests(unittest.TestCase):
    def test_conservative_classification_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'dump'
            (src / 'sub').mkdir(parents=True)
            tile = make_seamless_tile(64, 64, seed=1)
            tile.save(src / 'stone_tile.png')
            tile.save(src / 'sub' / 'stone_tile_dup.png')
            make_non_seamless_panel(64, 64).save(src / 'wall_panel.png')
            make_sprite_cutout(64, 64).save(src / 'hero_sprite.png')
            make_semi_transparent(64, 64).save(src / 'water_glow.png')
            make_font_sheet(128, 64).save(src / 'dialog_font.png')
            make_ui_frame(64, 64).save(src / 'menu_box.png')
            Image.new('RGB', (16, 16), (120, 80, 60)).save(src / 'tiny_icon.png')
            Image.new('RGB', (128, 16), (180, 40, 40)).save(src / 'hp_bar.png')
            Image.new('RGB', (64, 64), (90, 90, 90)).save(src / 'solid_gray.png')
            make_seamless_tile(47, 53, seed=2).save(src / 'odd_crop.png')

            inv = build_inventory(src)
            by_path = {it['path']: it for it in inv['items']}

            self.assertEqual(by_path['stone_tile.png']['category'], 'environment')
            self.assertEqual(by_path['stone_tile.png']['action'], 'enhance')
            self.assertTrue(by_path['stone_tile.png']['seams']['seamless_x'])
            self.assertTrue(by_path['stone_tile.png']['seams']['seamless_y'])

            self.assertEqual(by_path['wall_panel.png']['category'], 'environment')
            self.assertEqual(by_path['wall_panel.png']['action'], 'enhance')
            self.assertFalse(by_path['wall_panel.png']['seams']['seamless_x'])
            self.assertFalse(by_path['wall_panel.png']['seams']['seamless_y'])

            # Everything non-environment or uncertain must stay 'keep'
            for kept in (
                'hero_sprite.png', 'water_glow.png', 'dialog_font.png',
                'menu_box.png', 'tiny_icon.png', 'hp_bar.png', 'solid_gray.png', 'odd_crop.png',
            ):
                self.assertEqual(by_path[kept]['action'], 'keep', (kept, by_path[kept]['category'], by_path[kept]['reasons']))

            self.assertEqual(by_path['hero_sprite.png']['category'], 'sprite')
            self.assertEqual(by_path['dialog_font.png']['category'], 'font')
            self.assertEqual(by_path['tiny_icon.png']['category'], 'ui')
            self.assertEqual(by_path['hp_bar.png']['category'], 'ui')
            self.assertEqual(by_path['solid_gray.png']['category'], 'flat')
            self.assertEqual(by_path['odd_crop.png']['category'], 'uncertain')

            # Exact duplicate detection
            self.assertEqual(inv['summary']['duplicate_groups'], 1)
            self.assertIsNone(by_path['stone_tile.png']['duplicate_of'])
            self.assertEqual(by_path['sub/stone_tile_dup.png']['duplicate_of'], 'stone_tile.png')

    def test_malformed_and_unsupported_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'dump'
            src.mkdir()
            make_seamless_tile(64, 64).save(src / 'good.png')
            (src / 'corrupt.png').write_bytes(b'not a png at all')
            (src / 'empty.png').write_bytes(b'')
            (src / 'notes.txt').write_text('ignore me', encoding='utf-8')
            # Truncated PNG header
            valid_bytes = (src / 'good.png').read_bytes()
            (src / 'truncated.png').write_bytes(valid_bytes[:40])

            inv = build_inventory(src)
            self.assertEqual(inv['summary']['valid'], 1)
            self.assertEqual(inv['summary']['malformed'], 2)
            malformed_paths = {m['path'] for m in inv['malformed']}
            self.assertEqual(malformed_paths, {'corrupt.png', 'truncated.png'})
            skipped_reasons = {s['path']: s['reason'] for s in inv['skipped']}
            self.assertEqual(skipped_reasons['empty.png'], 'empty_file')
            self.assertEqual(skipped_reasons['notes.txt'], 'unsupported_extension')

            # Pixel-cap decompression bomb guard
            with patch('tools.environment.inventory.MAX_PIXELS', 1024):
                inv_cap = build_inventory(src)
                self.assertEqual(inv_cap['summary']['valid'], 0)
                self.assertTrue(any(m['path'] == 'good.png' for m in inv_cap['malformed']))


class EnvironmentStagingAndSafetyTests(unittest.TestCase):
    def test_existing_partial_survives_success_and_failed_save(self):
        with tempfile.TemporaryDirectory() as root:
            src, dst = Path(root) / 'src', Path(root) / 'dst'
            src.mkdir()
            dst.mkdir()
            make_seamless_tile().save(src / 'tile.png')
            existing = dst / 'tile.partial'
            existing.write_bytes(b'other work')
            self.assertEqual(stage_environment(src, dst)['stats']['enhanced'], 1)
            before = (dst / 'tile.png').read_bytes()
            with patch.object(Image.Image, 'save', side_effect=OSError('full')):
                self.assertEqual(stage_environment(src, dst, force=True)['stats']['failed'], 1)
            self.assertEqual(existing.read_bytes(), b'other work')
            self.assertEqual(list(dst.glob('*.partial')), [existing])
            self.assertEqual((dst / 'tile.png').read_bytes(), before)

    def test_unknown_manifest_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            src, dst = Path(root) / 'src', Path(root) / 'dst'
            src.mkdir()
            dst.mkdir()
            path = dst / 'manifest.json'
            path.write_bytes(b'{}')
            with self.assertRaises(ValueError):
                stage_environment(src, dst)
            self.assertEqual(path.read_bytes(), b'{}')

    def test_repeat_runs_cache_invalidation_pruning_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'dump'
            stg = root / 'staging'
            (src / 'area1').mkdir(parents=True)
            make_seamless_tile(64, 64, seed=1).save(src / 'area1' / 'floor.png')
            make_non_seamless_panel(64, 64).save(src / 'wall.bmp')
            make_sprite_cutout(64, 64).save(src / 'hero.png')

            # Pre-existing hand-made texture in staging must never be overwritten or removed
            stg.mkdir()
            handmade = stg / 'custom_manual.png'
            Image.new('RGB', (32, 32), (10, 200, 10)).save(handmade)
            handmade_collision = stg / 'wall.png'
            Image.new('RGB', (32, 32), (200, 10, 200)).save(handmade_collision)

            # Dry-run writes nothing
            dry = stage_environment(src, stg, strength=65, dry_run=True)
            self.assertEqual(dry['stats']['enhanced'], 1)
            self.assertEqual(dry['stats']['kept_unmanaged'], 1)
            self.assertEqual(dry['stats']['kept_unchanged'], 1)
            self.assertFalse((stg / 'manifest.json').exists())

            # First real run
            m1 = stage_environment(src, stg, strength=65)
            self.assertEqual(m1['stats']['enhanced'], 1)
            self.assertEqual(m1['stats']['cached'], 0)
            self.assertEqual(m1['stats']['kept_unmanaged'], 1)
            self.assertEqual(m1['stats']['kept_unchanged'], 1)
            out_floor = stg / 'area1' / 'floor.png'
            self.assertTrue(out_floor.is_file())
            self.assertFalse((stg / 'hero.png').exists())
            with Image.open(out_floor) as im:
                self.assertEqual(im.size, (128, 128))
                self.assertEqual(im.info.get('Software'), ENV_PACK_MARK)

            # Repeat run -> 100% cache hit
            m2 = stage_environment(src, stg, strength=65)
            self.assertEqual(m2['stats']['enhanced'], 0)
            self.assertEqual(m2['stats']['cached'], 1)

            # Config change -> invalidates cache
            m3 = stage_environment(src, stg, strength=85)
            self.assertEqual(m3['stats']['enhanced'], 1)
            self.assertEqual(m3['stats']['cached'], 0)

            # Modify source -> rebuilds only modified file
            make_seamless_tile(64, 64, seed=9).save(src / 'area1' / 'floor.png')
            m4 = stage_environment(src, stg, strength=85)
            self.assertEqual(m4['stats']['enhanced'], 1)
            self.assertEqual(m4['stats']['cached'], 0)

            # Remove source -> prunes stale managed output, keeps unmanaged files
            (src / 'area1' / 'floor.png').unlink()
            m5 = stage_environment(src, stg, strength=85)
            self.assertEqual(m5['stats']['pruned'], 1)
            self.assertFalse(out_floor.exists())
            self.assertTrue(handmade.is_file())
            self.assertTrue(handmade_collision.is_file())

            # Re-add source, stage, then rollback
            make_seamless_tile(64, 64, seed=3).save(src / 'area1' / 'floor.png')
            stage_environment(src, stg, strength=65)
            self.assertTrue(out_floor.is_file())
            rb = rollback_staging(stg)
            self.assertEqual(rb['removed'], 1)
            self.assertTrue(rb['manifest_removed'])
            self.assertFalse(out_floor.exists())
            self.assertFalse((stg / 'manifest.json').exists())
            self.assertTrue(handmade.is_file())
            self.assertTrue(handmade_collision.is_file())

    def test_traversal_and_directory_overlap_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src = root / 'dump'
            src.mkdir()
            make_seamless_tile(64, 64).save(src / 'a.png')

            for bad_stg in (src, src / 'nested', root):
                with self.assertRaises(ValueError):
                    stage_environment(src, bad_stg)

            stg = root / 'staging'
            stg.mkdir()
            with self.assertRaises(ValueError):
                _safe_target_path(stg, '../escape.png')
            with self.assertRaises(ValueError):
                _safe_target_path(stg, 'a/../../escape.png')

            # Simulated symlink skipped without being read
            with patch.object(Path, 'is_symlink', lambda self: self.name == 'a.png'):
                inv = build_inventory(src)
                self.assertEqual(inv['summary']['valid'], 0)
                self.assertEqual(inv['skipped'][0]['reason'], 'symlink_skipped')


class SeamQualityAlphaAndMemoryTests(unittest.TestCase):
    def test_wrap_padding_preserves_tile_edges_better_than_unpadded(self):
        # High-contrast periodic stripe/checker pattern that triggers ringing at unpadded borders
        w, h = 64, 64
        tile = Image.new('RGB', (w, h))
        px = tile.load()
        for y in range(h):
            for x in range(w):
                # Sharp vertical & horizontal transition right across the wrap boundary
                v = 220 if (x % 8) < 4 else 35
                u = 210 if (y % 8) < 4 else 40
                px[x, y] = (v, u, (v + u) // 2)

        padded_out = enhance_environment_2x(tile, strength=100, seamless_x=True, seamless_y=True)
        self.assertEqual(padded_out.size, (128, 128))
        # Compare seam wrap continuity on a 2x2 tiled mosaic vs interior period step:
        # For a period-8 pattern scaled 2x (period-16), column 0 and column 16 must match closely!
        p_px = padded_out.load()
        edge_vs_interior = sum(
            abs(p_px[0, y][c] - p_px[16, y][c]) + abs(p_px[127, y][c] - p_px[111, y][c])
            for y in range(128) for c in range(3)
        ) / (128 * 6.0)
        # Naive unpadded LANCZOS + UnsharpMask distorts borders relative to interior period
        naive = tile.resize((128, 128), Image.Resampling.LANCZOS).filter(
            ImageFilter.UnsharpMask(radius=1.4, percent=110, threshold=3)
        )
        n_px = naive.load()
        naive_err = sum(
            abs(n_px[0, y][c] - n_px[16, y][c]) + abs(n_px[127, y][c] - n_px[111, y][c])
            for y in range(128) for c in range(3)
        ) / (128 * 6.0)

        self.assertLess(edge_vs_interior, 2.0)
        self.assertLess(edge_vs_interior, naive_err)

    def test_tristate_alpha_and_no_dark_halo(self):
        img = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
        px = img.load()
        for y in range(8, 24):
            for x in range(8, 24):
                px[x, y] = (220, 200, 180, 127 if x < 16 else 255)
        out = enhance_environment_2x(img, strength=80)
        self.assertEqual(out.size, (64, 64))
        hist = out.getchannel('A').histogram()
        alphas = {i for i, cnt in enumerate(hist) if cnt > 0}
        self.assertTrue(alphas.issubset({0, 127, 255}))
        # Edge visible pixels must not darken toward black from transparent background bleed
        r, g, b, a = out.getpixel((16, 32))
        self.assertIn(a, (127, 255))
        self.assertGreater(r, 150)

    def test_bounded_memory_across_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'dump'
            stg = root / 'staging'
            src.mkdir()
            for i in range(24):
                make_seamless_tile(128, 128, seed=i).save(src / f'tile_{i:02d}.png')

            tracemalloc.start()
            try:
                manifest = stage_environment(src, stg, strength=65)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            self.assertEqual(manifest['stats']['enhanced'], 24)
            # Peak Python memory must stay well under 24 MiB for a 24-texture batch
            self.assertLess(peak, 24 * 1024 * 1024)

    def test_cli_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'dump'
            stg = root / 'staging'
            inv_json = root / 'inv.json'
            src.mkdir()
            make_seamless_tile(64, 64).save(src / 'grass.png')

            self.assertEqual(cli_main(['inventory', str(src), '--out', str(inv_json)]), 0)
            self.assertTrue(inv_json.is_file())
            self.assertEqual(json.loads(inv_json.read_text(encoding='utf-8'))['summary']['valid'], 1)
            self.assertEqual(cli_main(['stage', str(src), str(stg), '--dry-run']), 0)
            self.assertFalse((stg / 'grass.png').exists())
            self.assertEqual(cli_main(['stage', str(src), str(stg), '--strength', '70']), 0)
            self.assertTrue((stg / 'grass.png').is_file())
            self.assertEqual(cli_main(['rollback', str(stg)]), 0)
            self.assertFalse((stg / 'grass.png').exists())


if __name__ == '__main__':
    unittest.main()
