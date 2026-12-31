"""Local PS1 HD texture upscaler with 0-100% Old-to-HD blend slider (Pillow + optional Real-ESRGAN AI)."""
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image, ImageChops, ImageEnhance, ImageFilter
from PIL.PngImagePlugin import PngInfo
import launch

SUPPORTED_EXTS = {'.png', '.bmp', '.tga'}
# Written into generated PNGs, so a rebuild never replaces textures the player added by hand.
PACK_MARK = 'Granstream Reforged'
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


def _fill_hidden_rgb(rgba):
    """Give invisible pixels the colour of their neighbours.

    PS1 dumps store them as black, which any smoothing filter would drag into sprite edges.
    """
    mask = rgba.getchannel('A').point(lambda v: 255 if v else 0)
    if mask.getextrema()[0] == 255:
        return rgba.convert('RGB')
    solid = rgba.convert('RGB').convert('RGBA')
    solid.putalpha(mask)
    # RGBa is premultiplied, so the blur averages visible pixels only.
    spread = solid.convert('RGBa').filter(ImageFilter.BoxBlur(3)).convert('RGBA').convert('RGB')
    return Image.composite(rgba.convert('RGB'), spread, mask)


def _scale_alpha(alpha, target, smooth):
    """Resize alpha while keeping the three values Beetle PSX HW understands.

    0 is transparent and 255 opaque. Anything between is the PS1 semi-transparency flag, dumped as
    127, so an anti-aliased edge would render as a glowing, blended outline.
    """
    nearest = alpha.resize(target, Image.Resampling.NEAREST)
    semi = nearest.point(lambda v: 127 if 0 < v < 255 else v)
    if not smooth:
        return semi
    def grow(test):
        return alpha.point(lambda v: 255 if test(v) else 0).resize(target, Image.Resampling.BICUBIC)
    visible = grow(lambda v: v > 0).point(lambda v: 255 if v >= 128 else 0)
    is_semi = ImageChops.subtract(grow(lambda v: 0 < v < 255), grow(lambda v: v == 255)).point(lambda v: 255 if v else 0)
    levels = Image.composite(Image.new('L', target, 127), Image.new('L', target, 255), is_semi)
    return Image.composite(levels, Image.new('L', target, 0), visible)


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
        _fill_hidden_rgb(rgba).save(src_png, format='PNG')
        cmd = [str(exe), '-i', str(src_png), '-o', str(out_png), '-n', model, '-s', '4', '-f', 'png']
        res = subprocess.run(cmd, cwd=exe.parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             check=False, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if res.returncode != 0 or not out_png.is_file():
            return upgrade_image(rgba, q)
        with Image.open(out_png) as ai_raw:
            ai_rgb = ai_raw.convert('RGB')
    # Resize to target scale (2x for q<=50, 4x for q>50) and blend with nearest-neighbor original
    scale = scale_for_quality(q)
    target = (rgba.size[0] * scale, rgba.size[1] * scale)
    if ai_rgb.size != target:
        ai_rgb = ai_rgb.resize(target, Image.Resampling.LANCZOS)
    nearest = _fill_hidden_rgb(rgba).resize(target, Image.Resampling.NEAREST)
    out = Image.blend(nearest, ai_rgb, q / 100.0)
    out.putalpha(_scale_alpha(rgba.getchannel('A'), target, smooth=q > 35))
    return out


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
    rgb = _fill_hidden_rgb(rgba)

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

    blended_rgb.putalpha(_scale_alpha(rgba.getchannel('A'), target, smooth=q > 35))
    return blended_rgb


def _made_here(path):
    try:
        with Image.open(path) as im:
            return im.info.get('Software') == PACK_MARK
    except (OSError, ValueError, SyntaxError):
        return True  # unreadable, for example a file cut short by a crash


def unmarked(src_dir, dst_dir):
    """Count replacements that a build would skip: hand-made ones, or a pack from v0.3.0 or older."""
    targets = {(Path(dst_dir) / f.relative_to(src_dir)).with_suffix('.png') for f in list_textures(src_dir)}
    return sum(path.is_file() and not _made_here(path) for path in targets)


def build_pack(src_dir, dst_dir, quality, progress=None, use_ai=False, esrgan_exe=None, cancelled=None, report=None,
               overwrite=False):
    """Batch-upgrade all dumped textures from src_dir into dst_dir at the chosen quality (0-100).

    Runs outside the UI thread. progress(index, total, name) is called after each file and
    cancelled() before it. Returns the number written. report, if given, receives the counts of
    'kept' replacements without this tool's mark (written over if overwrite is set), 'failed' unreadable dumps, and whether the run was 'cancelled'.
    """
    src_dir = Path(src_dir)
    dst_dir = Path(dst_dir)
    report = {} if report is None else report
    report.update(kept=0, failed=0, cancelled=False)
    files = list_textures(src_dir)
    if not files:
        raise ValueError(
            f'No dumped textures found in {src_dir}. Play once with "Dump Textures" enabled in Beetle PSX HW first.'
        )
    dst_dir.mkdir(parents=True, exist_ok=True)
    ai_bin = find_esrgan(esrgan_exe) if use_ai else None
    mark = PngInfo()
    mark.add_text('Software', PACK_MARK)
    processed = 0
    total = len(files)
    for idx, src in enumerate(files, 1):
        if cancelled and cancelled():
            report['cancelled'] = True
            break
        rel = src.relative_to(src_dir)
        out_path = (dst_dir / rel).with_suffix('.png')
        if not overwrite and out_path.is_file() and not _made_here(out_path):
            report['kept'] += 1
        else:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            partial = out_path.with_suffix('.partial')
            try:
                with Image.open(src) as im:
                    upgraded = upgrade_image_ai(im, quality, ai_bin) if ai_bin else upgrade_image(im, quality)
            except (OSError, ValueError, SyntaxError):
                report['failed'] += 1
            else:
                try:
                    upgraded.save(partial, format='PNG', pnginfo=mark)
                    partial.replace(out_path)
                finally:
                    partial.unlink(missing_ok=True)
                processed += 1
        if progress:
            progress(idx, total, rel.name)
    return processed
