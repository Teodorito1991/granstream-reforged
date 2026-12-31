# v0.3.0 · Open-source HD graphics, Difficulty modes, HD Texture Studio and QoL overhaul

- Added **Beetle PSX HW (RetroArch GPL core)** backend for DuckStation-free HD 3D rendering: Vulkan/OpenGL drivers, `1×`–`16×` internal resolution (**Ultra 4K** preset), `32bpp` True Color, Supersampling (SSAA), PGXP geometry/texture/vertex-culling correction, MSAA, texture filtering (`nearest`, `bilinear`, `3-point`, `SABR`, `xBR`, `JINC2`), dithering control, `16:9` & `21:9` widescreen, CPU overclocking (`100%`–`200%`), GTE overclock, CD Precache (RAM), skip-BIOS fast boot, and full GameShark `.cht` cheat support.
- Shipped an original built-in Slang shader (`shaders/reforged-cinematic.slang`) with adaptive sharpening, filmic contrast, and subtle vignette, plus support for external RetroArch Slang presets.
- Added **HD Texture Studio** (`src/textures.py`): local, legal, alpha-safe texture upscaler with a **0%–100% Old PS1 ↔ Upgraded HD slider**, live Before/After preview, Pillow HD engine, and automatic optional **Real-ESRGAN AI 4×** (`realesrgan-ncnn-vulkan.exe`) detection.
- Upgraded **Mednafen** graphics with built-in OpenGL shader presets (**Original**, **CRT** `goat`, **Sharp** `autoipsharper`, **Smooth** `sabr`), scale (`2×`–`5×`), scanline opacity, aspect/stretch modes, and bilinear filtering.
- Added a **Difficulty** tab with **Standard**, **Veteran**, **Nightmare**, and **Custom** presets, launcher-enforced challenges (**Ironman**, **Crystal saves only**, **Authentic 1× speed**, **One-slot challenge**), opt-in `SLUS-00597` Balance & NG+/QoL modifiers, **Custom Difficulty Stat Caps**, and a **GameShark** manager compiling to Mednafen `psx.cht` and RetroArch `.cht`.
- Added gameplay & launcher QoL: **Live Rewind (`R`)**, **Modern Action-RPG** control presets (`WASD` + `J`/`K`), **Turbo Attack (`T`)**, **Companion Guide & Missables Tracker**, **Per-Slot Memory Card Manager** (Shift-JIS titles, single-slot delete/import), **Backup Rotation & History**, interactive **Mednafen Keyboard Bindings** editor, and a **Screenshot Gallery**.
- Updated the Windows installer (`installer/Setup.cs` & `build.ps1`) to `v0.3.0` with optional RetroArch + Beetle PSX HW installation.

# v0.2.0 · Windows installer and a choice of backends

- Added a Windows x64 online installer with a per-user runtime, pinned upstream downloads, SHA-256 checks and a Start menu shortcut.
- Added Mednafen 1.32.1 for native 4:3 rendering without DuckStation. Added backend selection, keyboard defaults, fullscreen, speed controls, local logs and separate raw cards.
- Kept the v0.1 DuckStation setup and its enhanced graphics options. Existing profiles keep their original backend.
- Added backend isolation and minimum-size regression tests. See [test scope](docs/INSTALL.md).

# v0.1.0 · Phase 1

- Replaced the command-line-only entry point with a resizable Tk launcher, original sky illustration, six pages, file wizard and background verification. Tk reuses the installed Python runtime. Pillow handles scaling and cropping. The emulator remains a separate process.
- Kept the Phase 0 CLI for diagnosis. Fixed the controller profile replacing keyboard bindings. Added simultaneous repeated bindings for port 1, alternate Start, explicit SDL indices, timed pointer macros and optional input display.
- Added strict desktop build validation, versioned JSON profiles, atomic writes, recent profile history, undo, corrupt configuration recovery, defaults, portable exports, session duration and duplicate-session exclusion.
- Added a raw PS1 card initializer, header and directory checksum validation, matching save detection, exclusive exports, guarded imports and automatic backups. Added a resume freshness marker and card-based Continue guidance.
- Added presets, configurable resolution and color, PGXP dependencies, texture filters, borderless request, performance display, optional sharpening, a guarded local widescreen experiment and a manifest for settings-based features.
- Added speed controls, optional state hotkeys, screenshot browsing, private diagnostics, compatibility evidence and desktop regression tests. No changes to the disc or the normal emulator profile.
