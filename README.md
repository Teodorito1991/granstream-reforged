# The Granstream Saga · Reforged

A Windows x64 launcher for the original USA PlayStation disc. Reforged manages setup, open-source HD graphics (**Mednafen** + optional **Beetle PSX HW**), difficulty & QoL modifiers, HD Texture Studio, per-slot memory cards, backups, screenshots, and session time. **DuckStation is not required.**

**[Download the Windows installer · v0.3.0](https://github.com/Teodorito1991/granstream-reforged/releases/download/v0.3.0/Reforged-Setup-0.3.0.exe)** · [Release notes and checksum](https://github.com/Teodorito1991/granstream-reforged/releases/tag/v0.3.0) · [Installation guide](https://github.com/Teodorito1991/granstream-reforged/blob/main/docs/INSTALL.md)

![Launcher with original sky illustration, shown in v0.1](docs/launcher.jpg)

## Start playing

1. Run the unsigned online installer on Windows 10 or 11 x64 with internet access. It downloads and verifies private copies of Python, Pillow and Mednafen. It leaves your system Python and other emulator installations alone.
2. Select your **USA SLUS-00597 single-track CUE** with its matching BIN alongside it. Choose your own **SCPH-5501 US BIOS** for Mednafen. Use the preselected emulator. Keep your game and firmware outside the installation.
3. Choose **Verify and finish**, then **Play**. After the BIOS and opening sequence, press Enter at the title. Use arrows and K to select New Game or Data Load.
4. Save at a green crystal and wait for confirmation. Use F12 to exit Mednafen. Continue guides you to Data Load when a card save exists.

No game, firmware, game artwork, patch payloads or save files are provided. This is an independent fan project. It launches the original disc through an emulator. It is not a native port. The installer never searches online for game files or firmware.

## Choose a backend

| | Mednafen 1.32.1 (Default) | Beetle PSX HW (Open-Source HD) | DuckStation (Legacy) |
|---|---|---|---|
| License / Stack | GPL v2, automatic install | GPL v2/v3 via RetroArch + `mednafen_psx_hw_libretro.dll` | External legacy build |
| BIOS | SCPH-5501 US | SCPH-5501 US | ps-22a US |
| Display | Native PS1 + OpenGL shaders (`goat` CRT, `sabr`, `autoipsharper`, scanlines) | Vulkan/OpenGL `1×`–`16×` Ultra 4K, `32bpp`, SSAA, PGXP, MSAA, `16:9`/`21:9`, built-in `reforged-cinematic` Slang shader, **HD Texture Studio** (0–100% Old↔HD slider + optional Real-ESRGAN AI) | Original, Enhanced, Remastered, Custom |
| Controls & QoL | In-app keybind editor + Classic/Modern Action presets | Classic/Modern Action presets, Analog → D-pad, Live Rewind (`R`), Turbo (`T`), CD Precache, GTE/CPU Overclock | DualSense via SDL + keyboard |
| Difficulty & Cheats | Presets, Challenges, Stat Caps + `30`/`80` GameShark (`psx.cht`) | Presets, Challenges, Stat Caps + full GameShark (`.cht`) | Presets & Challenges |
| Progress | Per-slot card manager, backup rotation & Companion Guide | Per-slot card manager, backup rotation & Companion Guide | Card, Data Load & conditional resume |

Use **Diagnostics → Change paths** to switch. **Each backend has its own memory card.** Use **Saves → Manage slots…** to copy individual saves between cards, or export/import a full `.mcd`. Keep backups until you have verified your progress.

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
