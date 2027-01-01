# The body in battle

The same GLB now works in exploration and in fights. This adds to [Articulated body](ARTICULATED.md) (template, export, install) and [Clothing detail](CLOTH.md) (textures, layers, metal).

## Using the local pack

1. Close the launcher and back up your entire `local/eon/` directory. These instructions require the private pack. The standard installation works without it.
2. Put the new core in `local/eon/`. Its SHA-256 is `c58b7c71d5c1bba6cab245ddaba25ee4a66601802a03498355bcc30f9c56df1f`. Keep `eon_head.bin`.
3. **Replace `local/eon/eon_profile.json`** with the matching private profile (SHA-256 `f9f46bc96cce2791a8a40ec5b0f45128a482fc33df2b2bf06d8940bc10c878bf`). It has the battle measurements, the fists, and the shields and swords.
4. Import the GLB again. The model itself needs no change. Asset lab then says "Works in battle".

| Core in `local/eon/` | Body formats it reads | Command line |
|---|---|---|
| `c58b7c71…`, v0.6.0 | RMR1, RMR2, RMR3 (battle) | default |
| `e313d8f9…`, clothing detail | RMR1, RMR2 | `--format 2` |
| `ab1c5a2d…`, in dev6 | RMR1 | `--format 1` |

Asset lab picks the format from the installed core. With a profile that has no battle part, it writes RMR2. An RMR1 or RMR2 file works as before, in exploration only.

## How it works

- **The battle figure** has 13 parts instead of 11: the same ones and two feet. It shares no polygon with the exploration figure. Its upper arms are 18% shorter. Torso, head, legs and the length from elbow to wrist are about the same. Fights are drawn at about half scale.
- **One mesh, two rigs.** The importer stretches the arms to fit, and hands each boot over from shin to foot around the ankle. An RMR3 file is an RMR2 file with this second rig at the end. Every field is checked.
- **Hands:** in fights each fist is an object of its own, apart from the sword and shield, and turns at the wrist by up to 108° in a swing. The profile lists both fists as two more parts. The mesh's own hands, past the wrist of `forearm_l` and `forearm_r`, follow them and hide the originals. The weapons are not touched.
- **Depth by the pixel:** with Vulkan, the mesh's triangles are compared with each other by the pixel, not sorted as a whole. Clothes that lie close together no longer show through each other in jagged patches, with no `layer` needed. Everything else in the scene keeps the game's own drawing order around the body. OpenGL still sorts whole triangles, and so does a picture that uses the console's mask bit.
- **Shield and sword:** the profile lists all eight shields and sixteen swords as `held` parts. The game still draws them itself, but they are compared with the mesh by the pixel too, so an arm behind the shield stays behind it. If one is see-through or not where its matrix says, it keeps the game's order as before.
- **Armour:** all eight are known. Whichever is worn, the same body replaces it.
- **Fallback:** the original body stays when parts are missing, see-through or out of place by over two pixels, when joints do not meet, and while the clothes turn into armour.
- **Squashed parts:** between two poses the game mixes matrices, which squashes parts for a few pictures. Joints now stay round and in place then. Before, the whole body went back to plain blending, or joints slipped by up to 1.9 units.

## Results

One PC, private saved states, and the made-up clothed mannequin of 9,600 triangles.

| Check | Result |
|---|---|
| The game's demo fight, seven saved states | New body in every picture, except one after some loads and 41 while the armour appears |
| Eight armours, 30 recorded poses each, fed to the renderer without the game | All 240 replaced. No original polygon left |
| B, reload and reset in a fight; exploration into battle | Work |
| Head alone and RMR1 bodies against the previous core, 10 pictures | No pixel differs |
| RMR2 body against the previous core, 5 pictures | 4 differ slightly, from the joint correction above |
| The joint itself, 270 recorded exploration joints | Moved by at most 0.08 units. Before: 1.9 |
| Normal Play with a temporary home folder | Works |
| Clean build from the patch | Same SHA-256 |
| Automated tests | 197 pass, and the texture tool's own |
| Faults put into the new code on purpose | 10 of 11 caught. The other removes a guard for parts squashed flat, and nothing visible changes |

| Drawn in a fight | Time per frame | Added to the original |
|---|---|---|
| Original | 3.08 ms | |
| Head | 3.61 ms | 0.53 ms |
| Head and body | 4.29 ms | 1.21 ms |

Best of three runs of 1,000 frames in one scene.

## Lark

`Lark.glb` (11 bones, 12,518 vertices, 24,212 triangles, colours by vertex, SHA-256 `1948115e0a0f…`) was imported from a copy, without any change to the model.

| Check | Result |
|---|---|
| Twenty saved states, up to 1,200 pictures each | Lark in every picture, except at most one after a load and about a second while the armour appears |
| Eight armours with fists, 30 poses each, outside the game | All 240 replaced. No original polygon left |
| Wrists at the strongest recorded bends: 108° with the sword, 48° with the shield | Closed, and the gloves stay on the grips. Before the fix, pale fists stuck out of the gloves |
| B, reload and reset, in exploration and in a fight | Work |
| Normal Play with a temporary home folder, importing as Asset lab does | Works |
| Time per frame in a fight | 5.97 ms. Original: 4.34 ms. Before the wrist fix: 5.94 ms |
| Time per frame in exploration | 2.18 ms. Original: 1.03 ms |

These times were taken in another session than the table above, so compare them only with each other.

### Depth by the pixel, shield and sword

| Check | Result |
|---|---|
| Jagged patches on sleeves, jacket, belt, scarf and boots | Gone in the scenes compared, with the same model. `layer` was tried first, by calculation: wrong pixels fell only from 7.4% to 6.8%, because one value per piece cannot suit every angle |
| Shield from the front (`battle55`, `battle58`) | The cuff no longer shows through |
| 34 pictures from 17 states against the previous core | The same pictures are replaced. At most 14 of the game's own pixels are newly covered in any of them |
| Shield and sword against the original game, two scenes | The same, but for 6 pixels at an edge |
| B, reload, reset, 4× MSAA, Ultra 4K, Original preset | Work |
| OpenGL against the previous core | No pixel differs, so the patches remain there |
| Eight armours, 30 poses each, outside the game | All 240 replaced |
| Head alone and older body files | Still work. Up to 65 pixels differ on the head, and 462 on the clothed mannequin |
| Time per frame in a fight | 6.18 ms. Previous core: 5.95 ms. Original: 4.37 ms |
| Time per frame in exploration, `demo17` | 4.24 ms. Previous core: 4.10 ms. Original: 2.54 ms |
| Faults put into the new code on purpose | 10 of 10 caught |

## Limits

- **Only one armour and one fight were seen in the game itself.** The other seven were checked outside it. Bosses, story fights and long sessions are untested.
- **Armour no longer shows.** The body looks the same whatever Eon wears.
- **With the profile from before the wrist fix, the fists stay original.** Use the newest `eon_profile.json` and import again. A mesh without hands grips with the end of its forearm.
- **Only one shield and one sword were seen in the game.** The others are known from the disc but not tried. With an older profile, the arm can still show through the shield.
- **The clean layers need Vulkan**, the default. OpenGL still shows jagged patches.
- While the armour appears, about a second in all, the original is shown, with the HD head if it is installed.
- A spell that tints or fades Eon was only tested with made-up shapes.
- Where two pieces of a model really cut into each other, the line where they cross shows. Lark has a few, at the shoulder pads, boots and coat tails. Move the pieces apart in the model, or give the upper one a [`layer`](CLOTH.md#author).

## Changed paths

`renderer/reforged-head.patch`, `renderer/README.md`, `tools/rig_import.py`, `src/beetle.py`, `src/profiles.py`, `src/app.py`, `installer/build.ps1`, `tests/synthetic_rig.py`, `tests/test_battle.py` (new), `tests/test_cloth.py`, `tests/test_eon.py`, and docs.
