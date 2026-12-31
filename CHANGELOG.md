# v0.3.0 · Open-source HD graphics, Difficulty modes and QoL overhaul

- Added **Beetle PSX HW (RetroArch GPL core)** backend for DuckStation-free HD 3D rendering: Vulkan/OpenGL drivers, `1×`–`8×` internal resolution, PGXP geometry & texture correction, MSAA, texture filtering (`nearest`, `bilinear`, `3-point`, `SABR`, `xBR`, `JINC2`), dithering control, `16:9` widescreen hack, CPU overclocking (`100%`–`200%`), skip-BIOS fast boot, left-analog-to-D-pad mapping, and full GameShark `.cht` cheat support.
- Upgraded **Mednafen** graphics with built-in OpenGL shader presets (**Original**, **CRT** `goat`, **Sharp** `autoipsharper`, **Smooth** `sabr`), scale (`2×`–`5×`), scanline opacity, aspect/stretch modes, and bilinear filtering.
- Added a **Difficulty** tab with **Standard**, **Veteran**, **Nightmare**, and **Custom** presets, launcher-enforced challenge modifiers (**Ironman mode**, **Crystal saves only**, **Authentic speed 1×**, **One-slot challenge**), and a **GameShark / Balance Cheats** manager compiling automatically to Mednafen `psx.cht` and RetroArch `.cht`.
- Added **Per-Slot Memory Card Manager** (Shift-JIS save title decoding, single-slot delete, and single-slot import across cards/backends), configurable **Backup Rotation & History** with one-click restore, an interactive **Mednafen Keyboard Bindings** editor, and a **Screenshot Gallery** with inline thumbnails.
- Added automatic migration for existing `v0.2.0` profiles and expanded desktop/backend regression tests.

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
