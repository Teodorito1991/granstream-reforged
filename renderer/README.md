# Head and body renderer

The patch contains renderer code only. No replacement model, game executable, RAM image or save state is included.

Install Visual Studio 2022 Community or Build Tools with Desktop development with C++, Git and Python. From this directory use a fresh checkout.

```powershell
git clone https://github.com/libretro/beetle-psx-libretro.git beetle
git -C beetle checkout --detach b4ec581b582bd170cfb45cc6378268e1231c9c6d
git -C beetle apply ../reforged-head.patch
python build.py
Get-FileHash mednafen_psx_hw_libretro.dll
```

The helper builds the interpreter with Vulkan. Keep this DLL separate from stock cores. Builds are repeatable: two folders on one PC gave SHA-256 `c58b7c71d5c1bba6cab245ddaba25ee4a66601802a03498355bcc30f9c56df1f`, which the launcher accepts. Another compiler version may give a different hash. Developers testing a reviewed local build can pin its SHA-256 in their own checkout under EON_PACK in src/beetle.py. Keep the model check intact. See [runtime setup](../docs/PHASE2.md#hd-eon).

The renderer uses model signatures and recent projection matrices to locate a matching draw pass. It covers exploration and battle. When the fit exceeds two pixels, or the head is drawn see-through, it retains the original geometry. It can also replace the body with a skinned, textured mesh in both. See [Articulated body](../docs/ARTICULATED.md), [Clothing detail](../docs/CLOTH.md) and [The body in battle](../docs/BATTLE.md). `tests/test_renderer.py`, `tests/test_articulated.py`, `tests/test_cloth.py` and `tests/test_battle.py` compile the renderer from this patch and check it with made-up shapes. The custom code is GPL v2 or later, with the combined Beetle core under GPL v2. See COPYING and the upstream file headers.
