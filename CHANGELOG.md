# v0.6.0

- Switched RetroArch to XAudio2 to avoid silent playback when WASAPI rejects the device format.
- Added Asset lab for local GLB imports, body visibility, texture scans, isolated 2× staging and rollback.
- Protected existing partial files during staging and rejected unknown manifests.

- The replacement body now works in battle too, with profiles for eight armours (one tested live), from the same GLB. Its hands grip the sword and shield. It needs the new local core, the new private profile and a fresh import. See [The body in battle](docs/BATTLE.md).
- With Vulkan, the replacement body, the shield and the sword are compared by the pixel. Clothes no longer show through each other in jagged patches, nor an arm through the shield.
- Joints stay round and in place while the game squashes a part between two poses.
- The exploration body can have a texture, metal shine and ordered clothing layers, and bent joints keep their width. This needs the new local core. Older body files draw as before. See [Clothing detail](docs/CLOTH.md).
- The renderer can replace Eon's whole body in exploration with a mesh that bends at the joints. It needs a new local core and a body file made by the player. No model is included.
- Added `tools/rig_import.py`, which turns a rigged GLB into that file and writes a template to model on.
- The original body stays when the parts do not line up, and while his clothes turn into armour. The HD head is unchanged. See [Articulated body](docs/ARTICULATED.md).

# v0.5.1 - HD battle support

- HD Eon now covers battles with an updated local core and the same model file. The first core still works for exploration.
- Removed the grey edge beside the HD head's jaw and neck.
- The original head stays when the game draws it see-through. Loading a state or resetting clears old matrices and draw tags.
- Renderer builds are repeatable. Added renderer tests that use no game data.

# v0.5.0 · Phase 2

- Integrated HD Eon into normal Play for compatible private installations. Added a profile switch, separate core state directories and the renderer source patch.
- Continued from v0.4.0 and kept both current backends. New profiles use Faithful 8× with 4:3 and native clock settings. Remastered and Ultra remain selectable.
- Added temporary Practice sessions from the active card or backup history. History now previews the saved locations and levels. A second occupied v0.3 card goes into backup history instead of replacing existing progress.
- Added Story, configurable hold-to-slow, a one-click Original gameplay baseline, and an effective settings report. Existing Standard profiles display as Classic.
- Stopped automatic RAM writes from imported or local profiles. Kept offline drafts. Native-speed challenges suppress overclocks. PGXP dependencies and Vulkan texture compatibility are resolved on launch. Added optional sprite filtering exclusion.
- Checked the actual RetroArch build, core option names and disc manifest. Added a headless, read-only guest diagnostic tool for the initial crystal and guardian, updated the guide, and documented [results and limits](docs/PHASE2.md).

# v0.4.0 · Audit fixes and DuckStation removal

**Beetle PSX HW**

- Cheats now load. The file is written to the per-core folder RetroArch reads.
- Graphics changes apply on every launch. RetroArch was reading its own per-core options after the first one.
- Saves go to the card the launcher shows and backs up. Cards that v0.3.0 left in a subfolder are recovered automatically.
- Fixed 21:9, the core's widescreen option, the OpenGL driver with Slang shaders, turbo, and the 100% CPU setting.
- Turned Supersampling off in Remastered and Ultra 4K. It reduces the picture to the original PS1 resolution.
- Save states moved to **F2** (save) and **F4** (load). F1 opens the menu. RetroArch's other default hotkeys no longer clash with game keys.
- Diagnostics shows the RetroArch log.

**Mednafen**

- Cheats now load. psx.cht has the disc header and condition lines Mednafen requires. Your own codes and other games are kept.
- Veteran, Nightmare and Ironman also lock Mednafen's save-state and rewind keys.
- Editing the keyboard keeps a configured gamepad.

**Difficulty, saves and textures**

- Stat caps and low-HP/MP modifiers only lower a value. They previously refilled it every frame.
- A named difficulty preset also switches off stat caps and personal codes.
- Backups are separate per backend, never collide, and skip unchanged cards. A damaged card is set aside so a backup can be restored.
- Importing a slot never overwrites another save, and a second copy gets its own name so the game can load it.
- HD Texture Studio builds in the background with progress and Cancel. It keeps hand-made textures and semi-transparency, and no longer leaves dark edges.

**Launcher and installer**

- Dialogs stay open after a change. Long lists scroll by wheel, scrollbar and keyboard. Esc closes a dialog.
- Restore defaults keeps guide progress, codes (switched off) and backup retention.
- Removed the DuckStation backend. See [how to bring your saves](docs/DUCKSTATION.md).
- Setup verifies RetroArch by SHA-256 and the core by the publisher's index, works where Windows tar.exe cannot open .7z files, retries downloads and cleans up after errors.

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
