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
