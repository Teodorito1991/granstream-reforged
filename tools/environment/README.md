# Environment Texture Inventory & Local Staging (`tools/environment`)

Standalone offline research and asset-preparation tool for **The Granstream Saga · Reforged** (`v0.6.0` track).

It inspects a user-provided local texture dump folder (for example `<game>-texture-dump/`), builds a deterministic offline inventory, conservatively classifies environment tiles, and optionally prepares **2× tile-edge-preserving enhancements** in a **separate staging directory** with an incremental manifest cache.

> **Privacy & copyright rule:** This tool never ships, downloads, or commits game files, BIOS, saves, or dumped/upscaled textures. All inputs and staged outputs stay strictly local on the user's machine.

---

## Commands

Run from the repository root:

```powershell
# 1. Offline dry-run inventory (read-only)
python -m tools.environment inventory "D:\path\to\game-texture-dump" --out "local\env-inventory.json"

# 2. Preview what would be enhanced without writing files
python -m tools.environment stage "D:\path\to\game-texture-dump" "local\SLUS-00597\env-staging" --dry-run

# 3. Stage 2x environment enhancements (incremental cache + manifest.json)
python -m tools.environment stage "D:\path\to\game-texture-dump" "local\SLUS-00597\env-staging" --strength 65

# 4. Roll back all manifest-tracked staged files (leaves hand-made files untouched)
python -m tools.environment rollback "local\SLUS-00597\env-staging"
```

---

## Conservative Classification Policy

The classifier defaults to `action: "keep"` whenever a texture is ambiguous. **UI, fonts, sprites, flat fills, and uncertain assets are left untouched.**

A texture is marked `category: "environment"` (`action: "enhance"`) **only** when all of the following hold:
1. **Strictly opaque** (`transparency.mode == "opaque"`). Any cutout (`0`), semi-transparent (`127`), or mixed alpha texture is kept unchanged (`sprite` or `uncertain`).
2. **PS1 tile-friendly dimensions**: both width and height in `[32, 512]`, both divisible by `8`, and aspect ratio `<= 4:1`. Tiny icons (`< 32px`) and thin HUD bars (`> 4:1`) are classified as `ui`.
3. **Non-flat, non-font surface detail**: more than `6` unique RGB colors, not a high-contrast bi-level glyph sheet (`font`), not a uniform-bordered UI dialog box (`ui`), mean RGB standard deviation `>= 6.0`, and mean local RGB gradient `>= 2.0`.

Exact duplicates are grouped by SHA-256 (`duplicates[]` and `item.duplicate_of`) so repeated VRAM dumps are immediately visible in the inventory.

---

## 2× Enhancement, Tile Edges & Alpha Safety

- **Exact 2× scale**: Every enhanced environment texture is written at `(width * 2, height * 2)` with the exact same relative path and filename stem (`.png`), matching Beetle PSX HW naming.
- **Tile-edge seam preservation**: Opposite edges (`left↔right`, `top↔bottom`) are measured during inventory. Seamless axes (`edge_diff <= 28.0`) are padded by **wrap-around (`tile`)** before 2× Lanczos + conservative unsharp detail lift; non-seamless axes are padded by **edge-clamp (`replicate`)** to prevent dark/bright border ringing, then cropped back to exact `2×` dimensions.
- **Tri-state PS1 alpha safety**: Even though the classifier only selects opaque textures, `enhance_environment_2x()` still separates alpha, bleeds visible RGB into transparent pixels via premultiplied blur (preventing dark halos), and preserves Beetle PSX HW's tri-state alpha (`0`, `127`, `255`).
- **Ownership marker**: Generated PNGs carry `Software = "Granstream Reforged Environment Prep"` (`ENV_PACK_MARK`). Any pre-existing file in the staging directory without this marker is treated as hand-made and is never overwritten or deleted.

---

## Incremental Cache & Manifest (`manifest.json`)

`staging_dir/manifest.json` records:
- `schema_version`, `tool_version`, `classifier_version`, `config_hash` (SHA-256 of `{scale, strength, classifier_version, schema_version}`)
- `summary` (inventory counts) and `stats` (`enhanced`, `cached`, `kept_unchanged`, `kept_unmanaged`, `pruned`, `failed`)
- `entries[rel_posix_path]`: `source_sha256`, `output_rel`, `output_sha256`, `category`, `width`, `height`, `output_width`, `output_height`, `seamless_x`, `seamless_y`, `status`

On repeat runs with unchanged `config_hash`, files whose `source_sha256` and staged `output_sha256` still match are skipped (`cached`). Changing `--strength` or modifying a source file rebuilds only what changed. Deleted or reclassified sources are pruned automatically (unless `--no-prune` is passed), without ever touching unmanaged files.

---

## Launcher integration

Asset lab now supports scans, staging and rollback. Promotion and separate texture activation remain future work.

1. **Dry-run preview in Texture Studio**: Call `tools.environment.inventory.build_inventory(dump_dir)` in a background thread to show counts (`environment` vs `kept` UI/fonts/sprites/uncertain) before any files are written.
2. **Isolated staging**: Call `tools.environment.staging.stage_environment(dump_dir, staging_dir, strength=q)` into a private staging folder (for example `local/SLUS-00597/env-staging/`) rather than directly into `<game>-texture-replacements/`.
3. **Opt-in promotion**: Only after the user reviews the staged summary/preview, copy or link staged files whose `Software == ENV_PACK_MARK` into `<game>-texture-replacements/` while continuing to skip any hand-made replacements (just as `src/textures.py` does with `PACK_MARK`).
4. **Separate profile key**: Keep an independent boolean/strength profile setting (e.g. `env_prep_enabled`, `env_prep_strength`) so users can toggle environment enhancements independently of the character renderer and full-pack Texture Studio.

---

## Rollback

- **Automated rollback (staging only):**
  ```powershell
  python -m tools.environment rollback "local\SLUS-00597\env-staging"
  ```
  Deletes **only** PNGs listed in `manifest.json` that still carry `ENV_PACK_MARK`, removes empty subdirectories, and removes `manifest.json`. Any hand-made or unmanaged files remain untouched.
- **Full manual rollback:** Because the staging directory is strictly separate from both `<game>-texture-dump/` and `<game>-texture-replacements/`, deleting the staging directory completely reverts all prepared assets without affecting saves, profiles, or live packs.

---

## Tests

Run the standalone test suite:

```powershell
python -m unittest discover -s tools/environment/tests -v
```

Covers: conservative classification, duplicate detection, malformed/corrupt/empty/oversized inputs, symlink & path-traversal safety, directory-overlap guards, repeat-run incremental caching, config/source invalidation, stale pruning, hand-made file preservation, rollback, wrap-padded tile-seam quality, tri-state alpha / halo safety, bounded peak memory (`tracemalloc`), and CLI end-to-end execution.

---

## Limitations

- **Heuristic classification only**: Without game-specific VRAM/material metadata, some genuine environment textures (for example alpha-cutout foliage, fences, or unusual non-multiple-of-8 crops) will be conservatively classified as `sprite` or `uncertain` and left unchanged.
- **Opaque environment focus**: Semi-transparent water/glass/glow environment textures are intentionally kept unchanged to avoid introducing PS1 alpha-blending artifacts.
- **2× Pillow filter scope**: Enhances at 2× using padded Lanczos + conservative unsharp masking; neural AI upscaling (Real-ESRGAN) and 4× scaling remain in `src/textures.py`.
- **No live gameplay verification**: The tool staged 73 of 413 local dump files during development. In-game inspection remains necessary before activating any replacements.
