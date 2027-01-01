# Clothing detail on the articulated body

The body can now carry a real texture, metal shine, ordered clothing layers and joints that keep their width. This adds to [Articulated body](ARTICULATED.md), which covers the template, the export and the install steps. A newer core also draws the body in fights: see [The body in battle](BATTLE.md).

## Compatibility

For v0.6.0 use the [battle setup](BATTLE.md) and reimport your GLB. The following table describes earlier versions.

| Core in `local/eon/` | RMR1 body (old format) | RMR2 body (new) |
|---|---|---|
| `e313d8f9…`, this branch | Drawn as before | Textured |
| `ab1c5a2d…`, in dev6 | Drawn as before | Not staged; head only |
| Both older cores | Head only | Head only |

Asset lab looks at the installed core and writes the format it reads. On the command line, `--legacy` writes RMR1.

## Author

| For | Do this |
|---|---|
| Small details, such as stitching and trim | Use a base colour texture and a UV map. PNG or JPEG, packed into the GLB. Repeats, mirrored repeats and the Mapping node work. |
| Layered clothing | Add a custom property `layer` to each material: 0 for the lowest, then 2, 4. One step brings it 20 units nearer in the sorting. Use 1 only where layers are tight or finely meshed. Enable **Custom Properties** in the glTF export. |
| Copper | Metallic 1, roughness about 0.25. Cloth: metallic 0. |
| Folds and creases | Bake occlusion into the base colour, or connect an occlusion map with the same UVs. |
| Padded boots, knees and elbows | Weight them normally. Joints keep their width. `--roundness 0` to `1` mixes in the old blending; the default is 1. |
| Pieces that meet | Put their edge points in the same place. The importer gives them the same weights. |
| A scarf | Weight it to the torso, or blend torso and head. It follows the bones. **There is no cloth simulation**, so it does not swing. |

All pictures go into one texture of at most 2048 by 2048. The importer keeps only the part each material uses, and reports it if it has to shrink them. Less repeating leaves more detail. `--atlas 1024` makes a file of about a quarter of the size.

## How it works

- **RMR2** is RMR1 followed by texture size, roundness, one record per vertex (UV, tint, shine) and the pixels. Every field is checked. A damaged file is ignored and the original body stays.
- **Drawing** uses the renderer's existing path for replacement textures, with blended sampling and five smaller levels for distance. No shader was changed. Each picture has a 16-pixel border so that smaller levels do not mix neighbours.
- **Fallback:** if the texture cannot be created, the same triangles are drawn in vertex colours. All rules that keep the original body are unchanged.
- **Joints** use the mean turn of the bones (dual quaternions) instead of the mean position. If the parts do not share a camera, the whole body uses the old blending for that picture. In this version a squashed bone did the same; [the next](BATTLE.md#how-it-works) keeps the joints round.

## Results

One PC (RTX 5080), private saved states, and a made-up clothed mannequin of 9,600 triangles with a shirt, a coat and copper bands.

| Check | Result |
|---|---|
| Narrowest ring at the most bent recorded elbow (68°) and knee (57°) | 100% of its width. Before: 84% and 88% |
| The same joints bent to 120° | 100%. Before: 53% and 50% |
| A coarse coat 6 mm over a shirt: points showing the wrong layer | 11% without `layer`, 1.6% with 1, none with 2 |
| Head alone and an RMR1 body against the dev6 core, 12 pictures | No pixel differs |
| B, reloads, reset, exploration into battle | As before. One original picture after each load |
| Original, Enhanced and Remastered presets, 21:9, texture replacement on | Textured |
| Damaged body file | Original body, HD head |
| Normal Play with a temporary home folder | Works |
| Clean build from the patch | Same SHA-256 |
| Faults put into the new code on purpose | 16 of 16 caught, after sharpening five tests |

| Drawn | Time per frame | Added to the original |
|---|---|---|
| Original | 2.81 ms | |
| Head | 3.23 ms | 0.42 ms |
| Head and RMR1 body, 9,600 triangles | 3.69 ms | 0.88 ms |
| Head and RMR2 body, 9,600 triangles | 3.71 ms | 0.90 ms |
| Head and RMR1 body, 38,400 triangles | 5.06 ms | 2.25 ms |
| Head and RMR2 body, 38,400 triangles | 5.13 ms | 2.32 ms |

Better of two runs of 1,200 frames in one scene.

## Tradeoffs and limits

- A full texture makes the body file about 13 MB instead of 0.5 MB. The largest texture with the largest allowed mesh still fits the 16 MiB limit.
- With the newest core and Vulkan, clothes are compared by the pixel and rarely need a `layer`. See [The body in battle](BATTLE.md#how-it-works).
- `layer` changes sorting only. Too high a value can show a coat through an arm in front of it. Stay at or below 200 units, or layer 10.
- Round joints can bulge slightly on the outside of a sharp bend, where plain blending sinks in.
- No transparency or cut-outs, normal maps, glow, or metal and roughness maps. The sliders are used instead. The light is still fixed to the camera, and shine does not reflect the scene.
- Shine is computed per vertex, so small copper parts need a few vertices.
- The renderer build has Vulkan only. OpenGL uses the standard core, as before.
- Exploration only. In battle Eon keeps his original body with the HD head.
- Not tested: the finished Lark model, a textured export from Blender, long sessions, rewind, slower PCs.

## Changed paths

`renderer/reforged-head.patch`, `renderer/README.md`, `tools/rig_import.py`, `src/beetle.py`, `src/app.py`, `installer/build.ps1` (packages this guide), `tests/synthetic_cloth.py`, `tests/test_cloth.py`, `tests/test_articulated.py`, `tests/test_rig_import.py`, `tests/test_renderer.py`, `tests/test_eon.py`, and the docs.
