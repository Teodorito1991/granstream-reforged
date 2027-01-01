"""Tile-edge-preserving 2x environment texture enhancement with tri-state PS1 alpha safety."""
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

PAD_PIXELS = 4


def _fill_hidden_rgb(rgba):
    """Bleed visible RGB into transparent pixels to prevent black halos during filtering."""
    mask = rgba.getchannel('A').point(lambda v: 255 if v else 0)
    if mask.getextrema()[0] == 255:
        return rgba.convert('RGB')
    solid = rgba.convert('RGB').convert('RGBA')
    solid.putalpha(mask)
    spread = solid.convert('RGBa').filter(ImageFilter.BoxBlur(3)).convert('RGBA').convert('RGB')
    return Image.composite(rgba.convert('RGB'), spread, mask)


def _scale_alpha_tristate(alpha, target):
    """Preserve PS1/Beetle PSX HW tri-state alpha (0 transparent, 127 semi, 255 opaque)."""
    nearest = alpha.resize(target, Image.Resampling.NEAREST)
    return nearest.point(lambda v: 127 if 0 < v < 255 else v)


def _pad_image(rgb, pad, wrap_x, wrap_y):
    """Pad an RGB image using wrap-around on seamless axes and edge-clamp on non-seamless axes."""
    w, h = rgb.size
    pw, ph = w + 2 * pad, h + 2 * pad
    out = Image.new('RGB', (pw, ph))
    src = rgb.load()
    dst = out.load()

    def map_coord(i, size, wrap):
        idx = i - pad
        if wrap:
            return idx % size
        if idx < 0:
            return 0
        if idx >= size:
            return size - 1
        return idx

    xs = [map_coord(x, w, wrap_x) for x in range(pw)]
    ys = [map_coord(y, h, wrap_y) for y in range(ph)]
    for y, sy in enumerate(ys):
        for x, sx in enumerate(xs):
            dst[x, y] = src[sx, sy]
    return out


def enhance_environment_2x(img, strength=65, seamless_x=False, seamless_y=False):
    """Produce a 2x environment texture preserving tile edges and tri-state transparency.

    - strength=0 produces pure 2x nearest-neighbor.
    - strength=1..100 blends 2x nearest-neighbor with padded Lanczos + conservative unsharp detail lift.
    - Wrap-around padding is used on seamless axes so repeating tiles stay seam-free.
    - Edge-clamp padding is used on non-seamless axes to eliminate dark/bright border ringing.
    """
    s = max(0, min(100, int(strength)))
    rgba = img.convert('RGBA')
    w, h = rgba.size
    target = (w * 2, h * 2)

    rgb = _fill_hidden_rgb(rgba)
    alpha = rgba.getchannel('A')

    if s == 0:
        out = rgb.resize(target, Image.Resampling.NEAREST)
        out.putalpha(_scale_alpha_tristate(alpha, target))
        return out

    pad = min(PAD_PIXELS, max(1, min(w, h) // 2))
    padded = _pad_image(rgb, pad, wrap_x=seamless_x, wrap_y=seamless_y)
    ptarget = (padded.size[0] * 2, padded.size[1] * 2)
    t = s / 100.0

    nearest_pad = padded.resize(ptarget, Image.Resampling.NEAREST)
    hd_pad = padded.resize(ptarget, Image.Resampling.LANCZOS)
    hd_pad = hd_pad.filter(
        ImageFilter.UnsharpMask(
            radius=1.0 + 0.4 * t,
            percent=int(40 + 70 * t),
            threshold=3,
        )
    )
    hd_pad = ImageEnhance.Contrast(hd_pad).enhance(1.0 + 0.08 * t)
    hd_pad = ImageEnhance.Color(hd_pad).enhance(1.0 + 0.05 * t)

    blended_pad = Image.blend(nearest_pad, hd_pad, t)
    crop_box = (pad * 2, pad * 2, (w + pad) * 2, (h + pad) * 2)
    out = blended_pad.crop(crop_box)
    out.putalpha(_scale_alpha_tristate(alpha, target))
    return out
