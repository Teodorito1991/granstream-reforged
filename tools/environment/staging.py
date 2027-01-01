"""Incremental local staging directory, manifest cache, and safe rollback for 2x environment prep."""
import hashlib
import json
from pathlib import Path
import tempfile
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from . import CLASSIFIER_VERSION, ENV_PACK_MARK, SCHEMA_VERSION, TOOL_VERSION
from .enhance import enhance_environment_2x
from .inventory import build_inventory, sha256_file

MANIFEST_NAME = 'manifest.json'


def _config_hash(strength):
    payload = json.dumps(
        dict(scale=2, strength=int(strength), classifier_version=CLASSIFIER_VERSION, schema_version=SCHEMA_VERSION),
        sort_keys=True,
    ).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def _atomic_write_bytes(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix='.partial') as tmp:
        tmp.write(raw)
        tmp_path = Path(tmp.name)
    try:
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)


def _is_managed_png(path):
    try:
        with Image.open(path) as im:
            return im.info.get('Software') == ENV_PACK_MARK
    except (OSError, ValueError, SyntaxError):
        return False


def _validate_separate_dirs(source_dir, staging_dir):
    src = Path(source_dir).resolve(strict=True)
    dst = Path(staging_dir).resolve()
    if src == dst or src in dst.parents or dst in src.parents:
        raise ValueError('Staging directory must be completely separate from the source texture directory.')
    return src, dst


def _safe_target_path(staging_root, rel_posix):
    rel = Path(rel_posix)
    if rel.is_absolute() or '..' in rel.parts:
        raise ValueError(f'Unsafe relative path: {rel_posix}')
    out_path = (staging_root / rel).with_suffix('.png')
    resolved_parent = out_path.parent.resolve()
    try:
        resolved_parent.relative_to(staging_root)
    except ValueError as err:
        raise ValueError(f'Target escapes staging directory: {rel_posix}') from err
    return out_path


def _load_manifest(staging_root):
    path = staging_root / MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get('schema_version') != SCHEMA_VERSION:
        return None
    if not isinstance(data.get('entries'), dict):
        return None
    return data


def _prune_empty_dirs(root):
    for p in sorted(root.rglob('*'), reverse=True):
        if p.is_dir():
            try:
                p.rmdir()
            except OSError:
                pass


def stage_environment(source_dir, staging_dir, strength=65, dry_run=False, force=False, prune=True):
    """Prepare 2x enhanced environment textures into staging_dir using an incremental manifest cache."""
    strength = max(0, min(100, int(strength)))
    src_root, dst_root = _validate_separate_dirs(source_dir, staging_dir)
    inv = build_inventory(src_root)
    cfg_hash = _config_hash(strength)
    prev = _load_manifest(dst_root)
    if not dry_run and prev is None and (dst_root / MANIFEST_NAME).exists():
        raise ValueError('Unrecognized staging manifest. Choose an empty staging directory.')
    prev_entries = prev['entries'] if (prev and prev.get('config_hash') == cfg_hash and not force) else {}
    all_prev_entries = prev['entries'] if prev else {}

    mark = PngInfo()
    mark.add_text('Software', ENV_PACK_MARK)

    stats = dict(
        enhanced=0,
        cached=0,
        kept_unchanged=0,
        kept_unmanaged=0,
        pruned=0,
        failed=0,
        dry_run=bool(dry_run),
    )
    new_entries = {}
    planned_outputs = set()

    for item in inv['items']:
        rel_posix = item['path']
        if item['action'] != 'enhance':
            stats['kept_unchanged'] += 1
            continue

        out_path = _safe_target_path(dst_root, rel_posix)
        out_rel = out_path.relative_to(dst_root).as_posix()
        planned_outputs.add(out_rel)

        # Incremental cache check
        cached = prev_entries.get(rel_posix)
        if (cached and cached.get('source_sha256') == item['sha256']
                and cached.get('output_rel') == out_rel
                and out_path.is_file()
                and sha256_file(out_path) == cached.get('output_sha256')):
            stats['cached'] += 1
            new_entries[rel_posix] = cached
            continue

        # Never overwrite a hand-made / non-managed texture already in staging
        if out_path.is_file() and not _is_managed_png(out_path):
            stats['kept_unmanaged'] += 1
            continue

        if dry_run:
            stats['enhanced'] += 1
            new_entries[rel_posix] = dict(
                source_sha256=item['sha256'],
                output_rel=out_rel,
                output_sha256=None,
                category=item['category'],
                width=item['width'],
                height=item['height'],
                output_width=item['width'] * 2,
                output_height=item['height'] * 2,
                seamless_x=item['seams']['seamless_x'],
                seamless_y=item['seams']['seamless_y'],
                status='would_enhance',
            )
            continue

        src_path = src_root / Path(rel_posix)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        partial = None
        try:
            with Image.open(src_path) as im:
                upgraded = enhance_environment_2x(
                    im,
                    strength=strength,
                    seamless_x=item['seams']['seamless_x'],
                    seamless_y=item['seams']['seamless_y'],
                )
            with tempfile.NamedTemporaryFile(dir=out_path.parent, suffix='.partial', delete=False) as tmp:
                partial = Path(tmp.name)
                upgraded.save(tmp, format='PNG', pnginfo=mark, optimize=True)
            partial.replace(out_path)
            out_digest = sha256_file(out_path)
        except (OSError, ValueError, SyntaxError):
            stats['failed'] += 1
            continue
        finally:
            if partial is not None:
                partial.unlink(missing_ok=True)

        stats['enhanced'] += 1
        new_entries[rel_posix] = dict(
            source_sha256=item['sha256'],
            output_rel=out_rel,
            output_sha256=out_digest,
            category=item['category'],
            width=item['width'],
            height=item['height'],
            output_width=item['width'] * 2,
            output_height=item['height'] * 2,
            seamless_x=item['seams']['seamless_x'],
            seamless_y=item['seams']['seamless_y'],
            status='staged',
        )

    # Prune stale manifest-tracked outputs whose source vanished or was reclassified
    if prune and not dry_run:
        for old_rel, old_entry in all_prev_entries.items():
            out_rel = old_entry.get('output_rel')
            if out_rel and out_rel not in planned_outputs:
                old_out = _safe_target_path(dst_root, out_rel)
                if old_out.is_file() and _is_managed_png(old_out):
                    old_out.unlink()
                    stats['pruned'] += 1
        if dst_root.is_dir():
            _prune_empty_dirs(dst_root)

    manifest = dict(
        schema_version=SCHEMA_VERSION,
        tool_version=TOOL_VERSION,
        classifier_version=CLASSIFIER_VERSION,
        config_hash=cfg_hash,
        scale=2,
        strength=strength,
        source_name=inv['source_name'],
        summary=inv['summary'],
        stats=stats,
        entries=new_entries,
    )
    if not dry_run:
        dst_root.mkdir(parents=True, exist_ok=True)
        _atomic_write_bytes(dst_root / MANIFEST_NAME, json.dumps(manifest, indent=2, sort_keys=True).encode('utf-8'))

    return manifest


def rollback_staging(staging_dir):
    """Remove only manifest-tracked, tool-marked staged PNGs and manifest.json."""
    dst_root = Path(staging_dir).resolve()
    manifest = _load_manifest(dst_root)
    if not manifest:
        return dict(removed=0, kept_unmanaged=0, manifest_removed=False)

    removed = 0
    kept_unmanaged = 0
    for entry in manifest['entries'].values():
        out_rel = entry.get('output_rel')
        if not out_rel:
            continue
        out_path = _safe_target_path(dst_root, out_rel)
        if not out_path.is_file():
            continue
        if _is_managed_png(out_path):
            out_path.unlink()
            removed += 1
        else:
            kept_unmanaged += 1

    manifest_path = dst_root / MANIFEST_NAME
    manifest_removed = False
    if manifest_path.is_file():
        manifest_path.unlink()
        manifest_removed = True
    if dst_root.is_dir():
        _prune_empty_dirs(dst_root)

    return dict(removed=removed, kept_unmanaged=kept_unmanaged, manifest_removed=manifest_removed)
