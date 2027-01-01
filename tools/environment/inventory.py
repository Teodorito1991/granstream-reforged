"""Offline dry-run texture inventory, duplicate detection, and conservative environment classifier."""
from collections import Counter
import hashlib
import math
import os
from pathlib import Path
from PIL import Image, ImageStat

from . import CLASSIFIER_VERSION, SCHEMA_VERSION, TOOL_VERSION

SUPPORTED_EXTS = {'.png', '.bmp', '.tga'}
MAX_FILE_BYTES = 16 * 1024 * 1024  # 16 MiB per texture file
MAX_PIXELS = 4096 * 4096  # Guard against decompression bombs
ENV_MIN_DIM = 32
ENV_MAX_DIM = 512
MAX_ASPECT_RATIO = 4.0
SEAM_DIFF_THRESHOLD = 28.0


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_scan_files(source_dir):
    """Safely enumerate supported texture files under source_dir without following symlinks."""
    root = Path(source_dir)
    if not root.exists() or not root.is_dir():
        raise ValueError(f'Source directory does not exist: {source_dir}')
    root = root.resolve(strict=True)

    found = []
    skipped = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(dirpath)
        # Prune symlinked subdirectories so os.walk never escapes source_dir
        kept_dirs = []
        for dname in sorted(dirnames):
            dpath = current / dname
            if dpath.is_symlink():
                skipped.append(dict(path=dpath.relative_to(root).as_posix(), reason='symlink_dir_skipped'))
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = current / fname
            rel_posix = fpath.relative_to(root).as_posix()
            if fpath.is_symlink():
                skipped.append(dict(path=rel_posix, reason='symlink_skipped'))
                continue
            try:
                resolved = fpath.resolve(strict=True)
                resolved.relative_to(root)
            except (OSError, ValueError):
                skipped.append(dict(path=rel_posix, reason='traversal_rejected'))
                continue
            if fpath.suffix.lower() not in SUPPORTED_EXTS:
                skipped.append(dict(path=rel_posix, reason='unsupported_extension'))
                continue
            try:
                size = resolved.stat().st_size
            except OSError:
                skipped.append(dict(path=rel_posix, reason='unreadable_stat'))
                continue
            if size == 0:
                skipped.append(dict(path=rel_posix, reason='empty_file'))
                continue
            if size > MAX_FILE_BYTES:
                skipped.append(dict(path=rel_posix, reason='file_too_large', bytes=size))
                continue
            found.append((rel_posix, resolved, size))
    return root, found, skipped


def analyze_transparency(rgba):
    """Inspect alpha channel using PS1/Beetle PSX HW tri-state semantics (0, 127, 255)."""
    w, h = rgba.size
    total = w * h
    alpha = rgba.getchannel('A')
    hist = alpha.histogram()
    transparent = hist[0]
    opaque = hist[255]
    semi = total - transparent - opaque

    # Check perimeter transparency (sprites/icons/HUD typically have transparent borders)
    px = alpha.load()
    border_total = 0
    border_trans = 0
    for x in range(w):
        border_total += 1
        if px[x, 0] == 0:
            border_trans += 1
        if h > 1:
            border_total += 1
            if px[x, h - 1] == 0:
                border_trans += 1
    for y in range(1, h - 1):
        border_total += 1
        if px[0, y] == 0:
            border_trans += 1
        if w > 1:
            border_total += 1
            if px[w - 1, y] == 0:
                border_trans += 1

    if transparent == 0 and semi == 0:
        mode = 'opaque'
    elif transparent > 0 and semi == 0:
        mode = 'cutout'
    elif semi > 0 and transparent == 0:
        mode = 'semi'
    else:
        mode = 'mixed'

    return dict(
        mode=mode,
        transparent_pixels=transparent,
        semi_pixels=semi,
        opaque_pixels=opaque,
        transparent_ratio=round(transparent / total, 4) if total else 0.0,
        semi_ratio=round(semi / total, 4) if total else 0.0,
        border_transparent_ratio=round(border_trans / border_total, 4) if border_total else 0.0,
    )


def analyze_seams(rgb):
    """Measure opposite-edge RGB discontinuity to detect wrap-around tileable axes."""
    w, h = rgb.size
    px = rgb.load()
    diff_x = 0.0
    if w >= 2:
        total_x = 0
        for y in range(h):
            l = px[0, y]
            r = px[w - 1, y]
            total_x += abs(l[0] - r[0]) + abs(l[1] - r[1]) + abs(l[2] - r[2])
        diff_x = total_x / (h * 3.0)

    diff_y = 0.0
    if h >= 2:
        total_y = 0
        for x in range(w):
            t = px[x, 0]
            b = px[x, h - 1]
            total_y += abs(t[0] - b[0]) + abs(t[1] - b[1]) + abs(t[2] - b[2])
        diff_y = total_y / (w * 3.0)

    return dict(
        edge_diff_x=round(diff_x, 2),
        edge_diff_y=round(diff_y, 2),
        seamless_x=bool(w >= 8 and diff_x <= SEAM_DIFF_THRESHOLD),
        seamless_y=bool(h >= 8 and diff_y <= SEAM_DIFF_THRESHOLD),
    )


def _rgb_metrics(rgb):
    """Compute conservative palette, contrast, and local gradient features on an RGB image."""
    w, h = rgb.size
    total = w * h
    colors = rgb.getcolors(maxcolors=256)
    unique_colors = len(colors) if colors is not None else 256

    stat = ImageStat.Stat(rgb)
    mean_std = sum(stat.stddev) / 3.0

    # Luminance distribution for font/bi-level glyph detection
    gray = rgb.convert('L')
    ghist = gray.histogram()
    dark = sum(ghist[:32])
    bright = sum(ghist[224:])
    extreme_ratio = (dark + bright) / total if total else 0.0
    mid_ratio = sum(ghist[48:208]) / total if total else 0.0

    # Mean local horizontal+vertical RGB gradient (distinguishes textured surfaces from smooth flat UI fills)
    px = rgb.load()
    grad_sum = 0.0
    grad_count = 0
    step_x = max(1, w // 64)
    step_y = max(1, h // 64)
    for y in range(0, h - 1, step_y):
        for x in range(0, w - 1, step_x):
            c = px[x, y]
            rx = px[x + 1, y]
            dy = px[x, y + 1]
            grad_sum += (
                abs(c[0] - rx[0]) + abs(c[1] - rx[1]) + abs(c[2] - rx[2])
                + abs(c[0] - dy[0]) + abs(c[1] - dy[1]) + abs(c[2] - dy[2])
            ) / 3.0
            grad_count += 2
    mean_grad = (grad_sum / grad_count) if grad_count else 0.0

    # Check if the outer 1-2px border is completely uniform (common in UI windows/frames)
    border_colors = Counter()
    for x in range(w):
        border_colors[px[x, 0]] += 1
        border_colors[px[x, h - 1]] += 1
    for y in range(1, h - 1):
        border_colors[px[0, y]] += 1
        border_colors[px[w - 1, y]] += 1
    border_total = sum(border_colors.values())
    border_uniformity = (border_colors.most_common(1)[0][1] / border_total) if border_total else 0.0

    return dict(
        unique_colors=unique_colors,
        mean_std=round(mean_std, 2),
        mean_grad=round(mean_grad, 2),
        extreme_ratio=round(extreme_ratio, 4),
        mid_ratio=round(mid_ratio, 4),
        border_uniformity=round(border_uniformity, 4),
    )


def classify_texture(rgba, trans, seams):
    """Conservatively classify a texture. Anything uncertain, UI, font, or sprite stays 'keep'."""
    w, h = rgba.size
    reasons = []

    # 1. Any transparency -> keep unchanged (sprites, cutouts, HUD, alpha foliage, effects)
    if trans['mode'] != 'opaque':
        reasons.append(f"alpha_{trans['mode']}")
        category = 'sprite' if trans['border_transparent_ratio'] >= 0.15 or trans['mode'] == 'cutout' else 'uncertain'
        return category, 'keep', 'high', reasons, {}

    rgb = rgba.convert('RGB')
    metrics = _rgb_metrics(rgb)

    # 2. Dimension guards
    lo, hi = min(w, h), max(w, h)
    aspect = hi / lo if lo else 999.0
    if lo < ENV_MIN_DIM:
        reasons.append('too_small_for_env')
        return 'ui', 'keep', 'high', reasons, metrics
    if aspect > MAX_ASPECT_RATIO:
        reasons.append('extreme_aspect_ratio')
        return 'ui', 'keep', 'high', reasons, metrics
    if hi > ENV_MAX_DIM:
        reasons.append('larger_than_ps1_vram_tile')
        return 'uncertain', 'keep', 'medium', reasons, metrics
    if (w % 8) != 0 or (h % 8) != 0:
        reasons.append('non_tile_aligned_dimensions')
        return 'uncertain', 'keep', 'medium', reasons, metrics

    # 3. Flat / solid fills (single color or near-zero variance)
    if metrics['unique_colors'] <= 1 or metrics['mean_std'] < 4.0:
        reasons.append('flat_or_solid_fill')
        return 'flat', 'keep', 'high', reasons, metrics

    # 4. Monochrome / bi-level font or glyph sheet detection
    if metrics['unique_colors'] <= 6 and metrics['extreme_ratio'] >= 0.75:
        reasons.append('bilevel_font_pattern')
        return 'font', 'keep', 'high', reasons, metrics
    if metrics['extreme_ratio'] >= 0.85 and metrics['mid_ratio'] <= 0.10:
        reasons.append('high_contrast_glyph_sheet')
        return 'font', 'keep', 'high', reasons, metrics
    if metrics['unique_colors'] <= 6:
        reasons.append('low_palette_ui_or_font')
        return 'ui', 'keep', 'medium', reasons, metrics

    # 5. UI panel/frame check (uniform solid border + low interior texture)
    if metrics['border_uniformity'] >= 0.92 and metrics['mean_grad'] < 12.0:
        reasons.append('uniform_ui_frame_border')
        return 'ui', 'keep', 'medium', reasons, metrics

    # 6. Minimum spatial texture detail check (rejects smooth UI gradients)
    if metrics['mean_std'] < 6.0 or metrics['mean_grad'] < 2.0:
        reasons.append('insufficient_surface_detail')
        return 'uncertain', 'keep', 'medium', reasons, metrics

    # Passed all conservative gates -> environment candidate
    reasons.append('opaque_textured_tile')
    if seams['seamless_x'] and seams['seamless_y']:
        reasons.append('seamless_xy')
    elif seams['seamless_x']:
        reasons.append('seamless_x')
    elif seams['seamless_y']:
        reasons.append('seamless_y')
    confidence = 'high' if (w in (32, 64, 128, 256) and h in (32, 64, 128, 256)) else 'medium'
    return 'environment', 'enhance', confidence, reasons, metrics


def build_inventory(source_dir):
    """Run an offline, read-only inventory of a user-provided texture directory."""
    root, files, skipped = safe_scan_files(source_dir)
    items = []
    malformed = []
    by_hash = {}

    prev_max = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        for rel_posix, abs_path, size in files:
            digest = sha256_file(abs_path)
            try:
                with Image.open(abs_path) as im:
                    w, h = im.size
                    if w <= 0 or h <= 0 or (w * h) > MAX_PIXELS:
                        raise ValueError(f'Image dimensions out of bounds: {w}x{h}')
                    fmt = im.format or abs_path.suffix.lstrip('.').upper()
                    orig_mode = im.mode
                    rgba = im.convert('RGBA')
                trans = analyze_transparency(rgba)
                seams = analyze_seams(rgba.convert('RGB'))
                category, action, confidence, reasons, metrics = classify_texture(rgba, trans, seams)
            except Exception as err:
                malformed.append(dict(path=rel_posix, sha256=digest, bytes=size, error=str(err)))
                continue

            by_hash.setdefault(digest, []).append(rel_posix)
            items.append(dict(
                path=rel_posix,
                sha256=digest,
                bytes=size,
                format=fmt,
                mode=orig_mode,
                width=w,
                height=h,
                transparency=trans,
                seams=seams,
                metrics=metrics,
                category=category,
                action=action,
                confidence=confidence,
                reasons=reasons,
                duplicate_of=None,
            ))
    finally:
        Image.MAX_IMAGE_PIXELS = prev_max

    # Annotate exact duplicates
    duplicates = []
    for digest, paths in sorted(by_hash.items()):
        if len(paths) > 1:
            canonical = paths[0]
            duplicates.append(dict(sha256=digest, canonical=canonical, members=paths, count=len(paths)))
    dup_lookup = {p: g['canonical'] for g in duplicates for p in g['members'][1:]}
    for item in items:
        if item['path'] in dup_lookup:
            item['duplicate_of'] = dup_lookup[item['path']]

    cat_counts = Counter(item['category'] for item in items)
    action_counts = Counter(item['action'] for item in items)
    summary = dict(
        total_scanned=len(files),
        valid=len(items),
        malformed=len(malformed),
        skipped=len(skipped),
        duplicate_groups=len(duplicates),
        duplicate_files=sum(g['count'] - 1 for g in duplicates),
        categories=dict(sorted(cat_counts.items())),
        actions=dict(sorted(action_counts.items())),
    )
    return dict(
        schema_version=SCHEMA_VERSION,
        tool_version=TOOL_VERSION,
        classifier_version=CLASSIFIER_VERSION,
        source_name=root.name,
        summary=summary,
        items=items,
        duplicates=duplicates,
        malformed=malformed,
        skipped=skipped,
    )
