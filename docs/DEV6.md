# Asset lab · v0.6.0

Use **Graphics → Advanced HD → Asset lab** with RetroArch selected. Environment staging works with stock Beetle. Model import requires your own compatible local pack. No private files are downloaded.

## Character model

Follow the [battle setup](BATTLE.md) for core and profile compatibility. Place the matching profile in `local/eon/eon_profile.json`. Use **Import GLB** with a rigged, uncompressed model in the template rest pose. Asset lab backs up the old rig in `local/eon/backups/`. Check for **Works in battle**, enable Body and HD Eon, and select Faithful with Vulkan. Disable texture dumping and texture replacement for this mode. B toggles the character substitutions. Body off keeps the head-only option.

Only one fight, armour, shield and sword were tested live. The clothing can intersect around shoulders, boots and coat tails. OpenGL can show jagged edges. See the [model guide](ARTICULATED.md).

## Review textures

Open **Graphics → Advanced HD → Asset lab**. **Scan** analyzes the selected disc's existing texture dump. **Stage 2×** creates review copies in `local/SLUS-00597/env-staging/`. **Open staging** shows the generated PNGs and manifest. **Clear staged** removes tool-marked outputs tracked by the manifest. Keep this folder dedicated to generated files. The classifier can mistake an opaque sprite for scenery. Review the results before using any in a live texture pack. This build never automatically activates the staged textures.

## Verification

Run the three test suites separately from the source checkout.

```powershell
python -m unittest discover -s tests
python -m unittest discover -s tools/environment/tests
python -m unittest discover -s tools/mesh_prep/tests
```

The Blender round trip used a generated mannequin with 11 bones, 3,450 vertices and 6,872 triangles. The local texture trial classified 73 of 413 PNGs as candidates. All 73 were cached on a second pass. These counts measure the pipeline, not the artistic quality or accuracy of classification.
