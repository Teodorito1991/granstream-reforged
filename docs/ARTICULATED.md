# Articulated body

The renderer can replace Eon's whole body in exploration with one skinned mesh that bends at the joints. The mesh comes from a rigged GLB file. It is optional and separate from the HD head, which still covers exploration and battle.

Textures, metal, clothing layers and round joints came later. See [Clothing detail](CLOTH.md). Fights came after that. See [The body in battle](BATTLE.md).

No model is included. The tests and the sample mannequin use made-up shapes.

## Files

| File | Where | Shared? |
|---|---|---|
| `tools/rig_import.py` | This repository | Yes |
| `renderer/reforged-head.patch` | This repository. Now holds head and body. | Yes |
| `eon_profile.json` | `extracted/rig/`. Part names, stance, joints and signatures, measured from the player's disc. | **No** |
| `eon_body.rig` | `local/eon/`, next to the head pack | **No**, if it is based on game art |

## Make a body

1. Write the template. It is an armature with a simple mannequin on it.

   ```powershell
   python tools/rig_import.py template extracted/rig/eon_profile.json template.glb
   ```

2. Import `template.glb` into Blender. Keep the armature, its bone names, rest pose and scale. Bone roll does not matter.
3. Model over the mannequin, then delete it. Parent the new mesh to the armature with weights. Extra bones, such as twists or fingers, follow the nearest named bone above them.
4. Export as **glTF Binary (.glb)** without compression. Include normals, vertex colours or materials, and skinning.
5. Build and check the file.

   ```powershell
   python tools/rig_import.py build extracted/rig/eon_profile.json body.glb eon_body.rig
   python tools/rig_import.py check eon_body.rig
   ```

The limit is 40,000 vertices and 40,000 triangles. The importer stops with a reason if a bone moved more than 2 cm, a vertex has no weight, or a bone name is unknown.

**One limb only:** add `--limb forearm_l` to `template`. The parts that own geometry are hidden and the rest stays original. Use `--replace upper_arm_l,forearm_l` with `build` to choose them yourself.

**Seams:** make each limb one closed surface that starts inside the trunk. Blend the weights across about a quarter of the bone on each side of an elbow or knee. A mesh that leaves out the head works with the HD head.

## Install

Put three files in the launcher's `local/eon/`: the core built from the current patch, `eon_head.bin` and `eon_body.rig`. Press **Play**. The report says "with the HD body in exploration". **B** switches head and body together. Delete `eon_body.rig` to go back to the head alone.

The launcher accepts core SHA-256 `e313d8f9a6d9841afdeff3ae6dfd202d87b307c0264bbea11ff0b878d73323fd`, the previous one (`ab1c5a2d…`) for bodies in the old format, and both earlier cores without body support. The body file has no fixed hash, because players make their own. The core checks every field and ignores a damaged file.

## How it decides

The game moves each part with its own matrix. The renderer keeps the last eight for every part, and the game picture each belongs to. To draw, all parts must come from **one** picture, match the game's own screen positions within two pixels on average, and meet at their joints. Otherwise the whole original body stays for that picture. It also stays when:

- the game draws Eon see-through,
- a needed part has no matrix yet, which takes one picture after loading a state or resetting,
- any point is too close to the camera,
- the battle figure is on screen too, while his clothes turn into armour.

A part that is out of view has no packets, so its own matrix and joints place it. One stale packet in five is tolerated, because the game leaves some behind.

Triangles are sorted by depth and drawn between the original packets, so scenery still covers the body. Light is soft and fixed to the camera. Colour follows the game's tint.

## Results

These are for the first version, with the core `ab1c5a2d…`. Newer ones are in [Clothing detail](CLOTH.md#results). Measured on one PC with private saved states and the sample mannequin (6,872 triangles).

| Check | Result |
|---|---|
| Limb first: arm, then leg | Both followed the game in 4 scenes, with the head |
| Full body, 13 exploration states of up to 500 frames | New body in every picture, except at most the first after loading, and 58 during the change into armour |
| Joint stretch over 184 recorded poses | 23 units at worst. Rigid pieces: 92 |
| Most bent elbow (68°) and knee (57°) | Narrowest ring keeps 84% and 88% of its width |
| Scenery in front | Correct by eye with a table, a stone block, a villager and bridge ropes |
| B, state reloads, reset, exploration into battle | Work. One original picture after each load |
| Head alone against the v0.5.1 core, 8 scenes | No pixel differs |
| Normal Play with a temporary home folder | Works |
| Clean build from the patch | Same SHA-256 |
| Automated tests | 133 pass, 31 new. They caught all 13 faults put into the renderer on purpose |

| Drawn | Time per frame | Added |
|---|---|---|
| Original | 2.77 ms | |
| Head | 3.01 ms | 0.24 ms |
| Head and body, 6,872 triangles | 3.49 ms | 0.72 ms |
| Head and body, 27,488 triangles | 4.44 ms | 1.67 ms |

Each time is the better of two runs of 1,200 frames in one scene.

## Limits

- Exploration only in this version. [Newer cores](BATTLE.md) cover fights.
- The generated mannequin passed an import and export cycle in Blender 4.5.17 LTS. A separately authored artist mesh remains untested.
- The light does not follow the lights in a scene.
- No enemies or townspeople. Not tested: long sessions, controllers, rewind, slower PCs.

## Next

1. Export one real model from Blender and run it through the importer.
2. Make Eon's body. Start with one arm and check it in game.
3. Measure the battle parts and build a second profile. Done: [The body in battle](BATTLE.md).

## Changed paths

`renderer/reforged-head.patch`, `renderer/README.md`, `tools/rig_import.py`, `src/beetle.py`, `src/profiles.py`, `tests/synthetic_rig.py`, `tests/test_articulated.py`, `tests/test_rig_import.py`, `tests/test_renderer.py`, `tests/test_eon.py`, and the docs.
