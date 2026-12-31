"""Tests for local HD texture upscaler and 0-100% Old-to-HD quality slider."""
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import profiles as m
import textures as tex


class TextureUpscaler(unittest.TestCase):
    def test_scale_and_alpha_preservation(self):
        img = Image.new('RGBA', (16, 16), (0, 0, 0, 0))
        for y in range(4, 12):
            for x in range(4, 12):
                img.putpixel((x, y), (200, 120, 60, 255))

        out0 = tex.upgrade_image(img, 0)
        self.assertEqual(out0.size, (16, 16))
        self.assertEqual(out0.getpixel((0, 0))[3], 0)

        out25 = tex.upgrade_image(img, 25)
        self.assertEqual(out25.size, (32, 32))
        self.assertEqual(out25.getpixel((0, 0))[3], 0)
        self.assertEqual(out25.getpixel((16, 16))[3], 255)

        out100 = tex.upgrade_image(img, 100)
        self.assertEqual(out100.size, (64, 64))
        self.assertEqual(out100.getpixel((0, 0))[3], 0)
        self.assertEqual(out100.getpixel((32, 32))[3], 255)

    def test_build_pack_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            src = root / 'dump'
            dst = root / 'replace'
            (src / 'sub').mkdir(parents=True)
            Image.new('RGBA', (16, 16), (80, 140, 200, 255)).save(src / 'a.png')
            Image.new('RGB', (32, 32), (200, 180, 90)).save(src / 'sub' / 'b.bmp')

            seen = []
            n = tex.build_pack(src, dst, 75, progress=lambda i, t, name: seen.append((i, t, name)))
            self.assertEqual(n, 2)
            self.assertEqual(len(seen), 2)
            self.assertTrue((dst / 'a.png').is_file())
            self.assertTrue((dst / 'sub' / 'b.png').is_file())
            with Image.open(dst / 'a.png') as im:
                self.assertEqual(im.size, (64, 64))

    def test_profile_quality_bounds(self):
        p = m.fresh()['profiles']['Default']
        for valid in (0, 25, 50, 100):
            m.check(dict(p, beetle_tex_quality=valid))
        for invalid in (-5, 105):
            with self.assertRaises(ValueError):
                m.check(dict(p, beetle_tex_quality=invalid))

    def test_esrgan_fallback_and_blend(self):
        from unittest.mock import patch
        img = Image.new('RGBA', (16, 16), (120, 80, 200, 255))
        # Missing binary falls back gracefully to Pillow HD
        out = tex.upgrade_image_ai(img, 80, Path('nonexistent_esrgan.exe'))
        self.assertEqual(out.size, (64, 64))
        # Mocked Real-ESRGAN binary writes 4x output and blends cleanly
        with tempfile.TemporaryDirectory() as d:
            fake_exe = Path(d) / 'realesrgan-ncnn-vulkan.exe'
            fake_exe.write_bytes(b'exe')
            def fake_run(cmd, **kw):
                out_path = Path(cmd[cmd.index('-o') + 1])
                Image.new('RGBA', (64, 64), (255, 255, 255, 255)).save(out_path, format='PNG')
                class R:
                    returncode = 0
                return R()
            with patch.object(tex.subprocess, 'run', side_effect=fake_run) as run_mock:
                res = tex.upgrade_image_ai(img, 50, fake_exe)
                run_mock.assert_called_once()
                self.assertEqual(res.size, (32, 32))


if __name__ == '__main__':
    unittest.main()
