# The Granstream Saga · Reforged

**v0.6.0 · Windows x64** · [Asset lab guide](docs/DEV6.md) · [Phase 2 findings](docs/PHASE2.md) · [Installation](docs/INSTALL.md) · [Changelog](CHANGELOG.md)

Reforged runs your USA PlayStation disc with Beetle PSX HW or Mednafen. Try a fight from an old save without restoring your card, slow down a difficult moment, and return to the original game settings in one click.

[Download stable v0.6.0](https://github.com/Teodorito1991/granstream-reforged/releases/download/v0.6.0/Reforged-Setup-0.6.0.exe) · [Checksums](https://github.com/Teodorito1991/granstream-reforged/releases/download/v0.6.0/SHA256SUMS.txt) · [Build from source](CONTRIBUTING.md). The installer is unsigned.

![Launcher with original sky illustration, shown in v0.1](docs/launcher.jpg)

## What’s new in v0.6.0

Open **Graphics → Advanced HD → Asset lab** to scan texture dumps and prepare 2× review copies. Staging keeps live replacements separate.

With a compatible private pack, one rigged GLB can now cover exploration and battle. The Vulkan renderer handles clothing layers, hand movement and depth against the sword and shield. Reimport your GLB with the updated core and profile. Look for **Works in battle**. See the [battle guide](docs/BATTLE.md) and [renderer source](https://github.com/Teodorito1991/granstream-reforged/tree/v0.6.0/renderer).

**Fresh installs use stock Beetle or Mednafen.** The installer excludes the game, BIOS, character models, private rig profile and custom core binary. The local character demo requires these separate files.

## Start playing

1. Run the online installer on Windows 10 or 11 x64. It automatically downloads private open-source copies of **Python, Pillow, RetroArch + Beetle PSX HW, and Mednafen** without touching your system installations.
2. Select your **USA SLUS-00597 single-track CUE** (with its matching BIN alongside it) and your **US PlayStation BIOS (`SCPH-5501` or `ps-22a`)**.
3. Choose **Verify and finish**, then **Play**. New Beetle profiles use Faithful at 8× and 4:3 with native timing. Existing profiles keep their selected presets.
4. Save at a green crystal and wait for confirmation. Use **F12** to exit.

No game, firmware, extracted game artwork or save files are provided. This is an independent fan project.

## Try the new features

- **Practice** opens a temporary copy under Saves or Backup history. Review the slot titles, launch, then choose Data Load. Saves, states and screenshots from this run disappear on exit. The regular card and playtime stay unchanged. Keep your own backups. A system crash may leave a temporary practice folder.
- **Story** enables hold-to-slow at half speed. Hold F7 on Beetle or the default backslash key on Mednafen. Choose Custom reaction time at 25%, 50%, 75% or Off. It slows the whole simulation, including audio.
- **Classic** keeps ordinary game balance. **Veteran** restricts state shortcuts. **Nightmare** adds native timing and a warning about multiple slots. These are launcher rules, not stronger enemy AI. Select **Original gameplay** to reset visual changes and assistance together. Undo reverses the last profile edit.
- **Effective settings** on Difficulty or Diagnostics explains conflicts and fallback behavior. **Crisp sprites** on Graphics → Advanced HD requests unfiltered sprite textures. Widescreen and ultrawide remain experimental because 2D layers stretch. Use 4:3 for original proportions.
- **Important for v0.4 players** · RAM modifiers, stat caps and personal codes remain editable as drafts. They no longer execute automatically. The live combat MP gauge and the old MP target disagreed. See [measurements](docs/PHASE2.md).

## Open-source backends

| | Beetle PSX HW (Default · Open-Source HD) | Mednafen 1.32.1 (Authentic Retro) |
|---|---|---|
| License / Stack | GPL v2/v3 via RetroArch + `mednafen_psx_hw_libretro.dll` | GPL v2 standalone |
| BIOS | US `SCPH-5501` or `ps-22a` | US `SCPH-5501` |
| Display | Vulkan/OpenGL `1×`–`16×` Ultra 4K, `32bpp`, SSAA, PGXP, MSAA, `16:9`/`21:9`, built-in `reforged-cinematic` Slang shader, **HD Texture Studio** (0–100% Old↔HD slider + optional Real-ESRGAN AI) | Native PS1 + OpenGL shaders (`goat` CRT, `sabr`, `autoipsharper`, scanlines) |
| Controls & QoL | Classic/Modern Action presets, Analog → D-pad, Live Rewind (`R`), Turbo (`T`), CD Precache, GTE/CPU Overclock | In-app keybind editor + Classic/Modern Action presets |
| Reaction time | Hold F7 in Story | Hold backslash in Story |
| Progress | Per-slot card manager, backup rotation & Companion Guide | Per-slot card manager, backup rotation & Companion Guide |

Use **Diagnostics → Change paths** to switch backends. **Each backend has its own memory card.** Use **Saves → Manage slots…** to copy individual saves between cards, or export/import a full `.mcd`.

### Beetle PSX HW keys

| Action | Key |
|---|---|
| Move / Start / Select | Arrow keys / Enter / Backspace |
| Cross / Circle / Square / Triangle | K / L / J / I |
| Shoulder buttons | Q / E and 1 / 3 |
| Rewind / Turbo Cross (when enabled) | Hold R / hold T |
| Save / load state (when enabled) | F2 / F4 |
| RetroArch menu / pause / fast-forward | F1 / F5 / F6 or hold grave accent |
| Screenshot / fullscreen / exit | F10 / F11 / F12 |

**Modern Action** moves with WASD and uses J / K / U / I, Shift / Space and Q / E. Check pad detection in RetroArch before play.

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
- [Moving from the retired DuckStation backend](docs/DUCKSTATION.md) and [early gameplay test report](docs/COMPATIBILITY.md)
- [Build and contribute](CONTRIBUTING.md) · [Third-party notices](third_party/README.md)
- [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [Difficulty and cheat manifest](patches/README.md)

Project source is published for inspection. No general reuse license has been selected for the project. Third-party components retain their own licenses.
