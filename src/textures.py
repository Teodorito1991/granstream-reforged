"""Local PS1 HD texture upscaler with 0-100% Old-to-HD blend slider (Pillow + optional Real-ESRGAN AI)."""
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image, ImageEnhance, ImageFilter
import launch

SUPPORTED_EXTS = {'.png', '.bmp', '.tga'}
DEFAULT_ESRGAN = launch.ROOT / 'tools' / 'realesrgan' / 'realesrgan-ncnn-vulkan.exe'


def find_esrgan(custom=None):
    """Locate an optional local realesrgan-ncnn-vulkan.exe binary."""
    candidates = []
    if custom:
        candidates.append(Path(custom))
    candidates.append(DEFAULT_ESRGAN)
    on_path = shutil.which('realesrgan-ncnn-vulkan')
    if on_path:
        candidates.append(Path(on_path))
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None


def upgrade_image_ai(img, quality, esrgan_exe, model='realesrgan-x4plus-anime'):
    """Upscale a texture via Real-ESRGAN (4x neural AI) and blend with original PS1 pixels by quality (0-100)."""
    q = max(0, min(100, int(quality)))
    rgba = img.convert('RGBA')
    if q == 0:
        return rgba
    exe = find_esrgan(esrgan_exe)
    if not exe:
        return upgrade_image(rgba, q)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        src_png = tmp_dir / 'in.png'
        out_png = tmp_dir / 'out.png'
        rgba.save(src_png, format='PNG')
        cmd = [str(exe), '-i', str(src_png), '-o', str(out_png), '-n', model, '-s', '4', '-f', 'png']
        res = subprocess.run(cmd, cwd=exe.parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if res.returncode != 0 or not out_png.is_file():
            return upgrade_image(rgba, q)
        with Image.open(out_png) as ai_raw:
            ai_rgba = ai_raw.convert('RGBA')
    # Resize to target scale (2x for q<=50, 4x for q>50) and blend with nearest-neighbor original
    scale = scale_for_quality(q)
    target = (rgba.size[0] * scale, rgba.size[1] * scale)
    if ai_rgba.size != target:
        ai_rgba = ai_rgba.resize(target, Image.Resampling.LANCZOS)
    nearest = rgba.resize(target, Image.Resampling.NEAREST)
    t = q / 100.0
    r1, g1, b1, a1 = nearest.split()
    r2, g2, b2, a2 = ai_rgba.split()
    rgb = Image.blend(Image.merge('RGB', (r1, g1, b1)), Image.merge('RGB', (r2, g2, b2)), t)
    alpha = a1 if q <= 35 else Image.blend(a1, a2, min(1.0, (q - 35) / 65.0))
    rr, gg, bb = rgb.split()
    return Image.merge('RGBA', (rr, gg, bb, alpha))


def dump_dir(cue):
    cue_path = Path(cue)
    return cue_path.parent / f'{cue_path.stem}-texture-dump'


def replace_dir(cue):
    cue_path = Path(cue)
    return cue_path.parent / f'{cue_path.stem}-texture-replacements'


def list_textures(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(
        p for p in folder.rglob('*')
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    )


def scale_for_quality(quality):
    q = max(0, min(100, int(quality)))
    if q <= 0:
        return 1
    if q <= 50:
        return 2
    return 4


def upgrade_image(img, quality):
    """Upgrade a PS1 texture according to quality slider (0 = original, 100 = max HD).

    Separates RGB and Alpha so transparent sprites/HUD elements stay crisp without dark halos.
    """
    q = max(0, min(100, int(quality)))
    rgba = img.convert('RGBA')
    if q == 0:
        return rgba

    scale = scale_for_quality(q)
    w, h = rgba.size
    target = (w * scale, h * scale)
    t = q / 100.0  # 0.0 -> 1.0 blend factor

    # Separate RGB and Alpha to avoid halo artifacts around transparent pixels
    r, g, b, a = rgba.split()
    rgb = Image.merge('RGB', (r, g, b))

    # Crisp nearest-neighbor baseline (preserves original pixel grid)
    nearest_rgb = rgb.resize(target, Image.Resampling.NEAREST)

    # Smooth HD upscale path: multi-step Lanczos + edge-aware smoothing + adaptive sharpen
    if scale == 4:
        mid = rgb.resize((w * 2, h * 2), Image.Resampling.LANCZOS)
        hd_rgb = mid.resize(target, Image.Resampling.LANCZOS)
    else:
        hd_rgb = rgb.resize(target, Image.Resampling.LANCZOS)

    # Subtle denoise for high quality settings before sharpening
    if q >= 60:
        hd_rgb = hd_rgb.filter(ImageFilter.SMOOTH)

    # Unsharp mask scales smoothly with quality
    sharp_percent = int(45 + 115 * t)
    sharp_radius = 1.0 + 0.8 * t
    hd_rgb = hd_rgb.filter(ImageFilter.UnsharpMask(radius=sharp_radius, percent=sharp_percent, threshold=3))

    # Subtle clarity/contrast lift (keeps original palette faithful)
    hd_rgb = ImageEnhance.Contrast(hd_rgb).enhance(1.0 + 0.12 * t)
    hd_rgb = ImageEnhance.Color(hd_rgb).enhance(1.0 + 0.08 * t)

    # Blend between authentic nearest-neighbor pixels and HD upgraded image
    blended_rgb = Image.blend(nearest_rgb, hd_rgb, t)

    # Alpha channel: keep binary transparency crisp at low quality, smooth anti-aliased edges at high quality
    if q <= 35:
        out_a = a.resize(target, Image.Resampling.NEAREST)
    else:
        a_near = a.resize(target, Image.Resampling.NEAREST)
        a_smooth = a.resize(target, Image.Resampling.BICUBIC)
        out_a = Image.blend(a_near, a_smooth, min(1.0, (q - 35) / 65.0))

    r2, g2, b2 = blended_rgb.split()
    return Image.merge('RGBA', (r2, g2, b2, out_a))


def build_pack(src_dir, dst_dir, quality, progress=None, use_ai=False, esrgan_exe=None):
    """Batch-upgrade all dumped textures from src_dir into dst_dir at the chosen quality (0-100)."""
    src_dir = Path(src_dir)
    dst_dir = Path(dst_dir)
    files = list_textures(src_dir)
    if not files:
        raise ValueError(
            f'No dumped textures found in {src_dir}. Play once with "Dump Textures" enabled in Beetle PSX HW first.'
        )
    dst_dir.mkdir(parents=True, exist_ok=True)
    ai_bin = find_esrgan(esrgan_exe) if use_ai else None
    processed = 0
    total = len(files)
    for idx, src in enumerate(files, 1):
        rel = src.relative_to(src_dir)
        out_path = (dst_dir / rel).with_suffix('.png')
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            upgraded = upgrade_image_ai(im, quality, ai_bin) if ai_bin else upgrade_image(im, quality)
            upgraded.save(out_path, format='PNG', optimize=True)
        processed += 1
        if progress:
            progress(idx, total, rel.name)
    return processed
