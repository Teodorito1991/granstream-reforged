# Field model renderer

The patch contains renderer code only. No replacement model, game executable, RAM image or save state is included.

Install Visual Studio 2022 Community or Build Tools with Desktop development with C++, Git and Python. From this directory use a fresh checkout.

```powershell
git clone https://github.com/libretro/beetle-psx-libretro.git beetle
git -C beetle checkout --detach b4ec581b582bd170cfb45cc6378268e1231c9c6d
git -C beetle apply ../reforged-head.patch
python build.py
Get-FileHash mednafen_psx_hw_libretro.dll
```

The helper builds the interpreter with Vulkan. Keep this DLL separate from stock cores. A rebuild may have a different hash due to the linker timestamp and toolchain. Developers testing a reviewed local build can pin its SHA-256 in their own checkout under EON_PACK in src/beetle.py. Keep the model check intact. See [runtime setup](../docs/PHASE2.md#hd-eon).

The renderer uses model signatures and recent projection matrices to locate a matching draw pass. When the fit exceeds two pixels it retains the original geometry. The custom code is GPL v2 or later, with the combined Beetle core under GPL v2. See COPYING and the upstream file headers.
