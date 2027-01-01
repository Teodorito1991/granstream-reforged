# Offline mesh preparation

Run this tool from the source checkout. Use Blender 4.5 with the executable on PATH or set BLENDER_EXE. The tool reports triangle counts and refuses topology edits on skinned models. Use cleanup only on standalone rigid props. Keep your original files and inspect the results in Blender.

```powershell
# Report triangle budget, UV/color/material inventory, and skin-weight status
python -m tools.mesh_prep report "temp\satchel_raw.glb" --role accessory

# Non-destructive cleanup into a separate file
python -m tools.mesh_prep cleanup "temp\satchel_raw.glb" "temp\satchel_clean.glb" --role accessory --target-tris 3000

# Run unit + live headless Blender 4.5 tests
python -m unittest discover -s tools/mesh_prep/tests -v
```

---

## 6. Limitations

- **glTF vertex-color naming:** Blender's glTF 2.0 exporter/importer normalizes custom color attribute names (`Satchel_Wear` → `Color` / `Color.001`) on round-trip through `.glb`; `.blend` preserves exact attribute names.
- **No automatic retopology:** Collapse decimation preserves UVs and materials well for rigid accessories, but deformable meshes with existing skin weights are intentionally refused and should be retopologized/re-weighted manually in Blender.
- **Synthetic prop validation only:** Tested on Lark's procedural copper courier satchel; live visual inspection on ComfyUI-generated props in Blender/viewport is still recommended before final rigging.
