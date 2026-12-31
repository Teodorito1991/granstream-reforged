# The Granstream Saga · Reforged

A 100% open-source Windows x64 launcher for your original USA PlayStation disc (`SLUS-00597`). Out of the box, Reforged installs **Beetle PSX HW (RetroArch GPL)** configured for **8× HD, 16:9 widescreen, 32-bit true color, PGXP, `reforged-cinematic` Slang shader, instant CD precache, and HD Texture Studio** — plus **Mednafen** for authentic 4:3 CRT retro play. **Zero DuckStation required.**

**[Download the Windows installer · v0.3.0](https://github.com/Teodorito1991/granstream-reforged/releases/download/v0.3.0/Reforged-Setup-0.3.0.exe)** · [Release notes and checksum](https://github.com/Teodorito1991/granstream-reforged/releases/tag/v0.3.0) · [Installation guide](https://github.com/Teodorito1991/granstream-reforged/blob/main/docs/INSTALL.md)

![Launcher with original sky illustration, shown in v0.1](docs/launcher.jpg)

## Start playing

1. Run the online installer on Windows 10 or 11 x64. It automatically downloads private open-source copies of **Python, Pillow, RetroArch + Beetle PSX HW, and Mednafen** without touching your system installations.
2. Select your **USA SLUS-00597 single-track CUE** (with its matching BIN alongside it) and your **US PlayStation BIOS (`SCPH-5501` or `ps-22a`)**.
3. Click **Verify and finish**, then **Play** — Reforged boots directly into **8× HD · 16:9 widescreen · PGXP · Reforged Cinematic shader**.
4. Save at a green crystal and wait for confirmation. Use **F12** to exit.

No game, firmware, game artwork, patch payloads or save files are provided. This is an independent fan project.

## Open-source backends

| | Beetle PSX HW (Default · Open-Source HD) | Mednafen 1.32.1 (Authentic Retro) |
|---|---|---|
| License / Stack | GPL v2/v3 via RetroArch + `mednafen_psx_hw_libretro.dll` | GPL v2 standalone |
| BIOS | US `SCPH-5501` or `ps-22a` | US `SCPH-5501` |
| Display | Vulkan/OpenGL `1×`–`16×` Ultra 4K, `32bpp`, SSAA, PGXP, MSAA, `16:9`/`21:9`, built-in `reforged-cinematic` Slang shader, **HD Texture Studio** (0–100% Old↔HD slider + optional Real-ESRGAN AI) | Native PS1 + OpenGL shaders (`goat` CRT, `sabr`, `autoipsharper`, scanlines) |
| Controls & QoL | Classic/Modern Action presets, Analog → D-pad, Live Rewind (`R`), Turbo (`T`), CD Precache, GTE/CPU Overclock | In-app keybind editor + Classic/Modern Action presets |
| Difficulty & Cheats | Presets, Challenges, Stat Caps + full GameShark (`.cht`) | Presets, Challenges, Stat Caps + `30`/`80` GameShark (`psx.cht`) |
| Progress | Per-slot card manager, backup rotation & Companion Guide | Per-slot card manager, backup rotation & Companion Guide |

Use **Diagnostics → Change paths** to switch backends. **Each backend has its own memory card.** Use **Saves → Manage slots…** to copy individual saves between cards, or export/import a full `.mcd`.

### Mednafen keys

| Action | Key |
|---|---|
| Start / Select | Enter / Backspace |
| Move | Arrow keys |
| Cross / Circle / Square / Triangle | K / L / J / I |
| Shoulder buttons | Q / E and 1 / 3 |
| Configure controller 1 | Alt + Shift + 1 |
| Fullscreen / screenshot | Alt + Enter / F9 |
| Fast-forward / exit | Grave accent / F12 |

## Documentation

- [Installation, troubleshooting, updates and removal](docs/INSTALL.md)
- [DuckStation settings](docs/DUCKSTATION.md) and [gameplay test report](docs/COMPATIBILITY.md)
- [Build and contribute](CONTRIBUTING.md) · [Third-party notices](third_party/README.md)
- [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [Enhancement framework](patches/README.md)

Project source is published for inspection. No general reuse license has been selected for the project. Third-party components retain their own licenses.
