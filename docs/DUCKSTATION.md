# Optional DuckStation backend

These v0.1 instructions apply after selecting DuckStation in Diagnostics → Change paths. Use the [current installer guide](../README.md) for a new installation.

A Windows launcher for your own US copy of The Granstream Saga. Start with **Reforged.cmd**. The first run verifies your files. Subsequent runs open Home directly. This source release uses a separately installed emulator.

## Setup

1. Extract the entire folder to a writable directory. Use Python 3.11+ with Tk, pythonw and Pillow. Tested with Python 3.15.1 and Pillow 13. Install the Python dependency with `python -m pip install -r requirements.txt` if needed.
2. Browse to your single-track USA CUE with its matching BIN alongside it, your ps-22a.bin and your own DuckStation x64 0.1-13474-gc3d9e030c executable. Keep all three outside local/SLUS-00597. The desktop verifier pins the exact track, firmware and emulator SHA-256. Other builds require a new compatibility pass.
3. Choose **Verify and finish**, then **Play**. Wait through the normal BIOS sequence. Focus the game and press Enter or DualSense Options at Push Start. Choose New Game or Data Load. The default highlighted item can be Data Load.
4. Save at a green crystal and wait for confirmation before exiting. **Play** always boots from disc. **Continue** resumes a fresh compatible exit state when available. Otherwise it reminds you to choose Data Load and your slot after boot. Check the caption under Continue. Some exits produce no state.

## Everyday use

| Page | Actions |
|---|---|
| Graphics | Original uses 1× and 4:3. Enhanced uses 4×, PGXP geometry and texture correction, filtered textures and scaled dithering. Remastered uses 8×, JINC2 with binary alpha and true color. Custom retains current values for editing. Fixed 4:3 locks out wide. Fullscreen is configured for borderless. |
| Controls | Choose keyboard plus SDL 0 or 1, or keyboard alone. Enable input display to troubleshoot. Change F6 speed from 2× to 5×. |
| Saves | Back up before experimenting. Export to a new .mcd file. Import replaces the **whole shared card** after backup and invalidates Continue's resume marker. Only raw 128 KiB cards with matching one-block saves are accepted. F10 screenshots are stored locally. |
| Profiles | Duplicate before experimenting. Changes save immediately. Export a settings-only JSON to move between machines. Undo restores one profile edit in the current session. Profiles share saves, states and total session time. |
| Diagnostics | Verify or change paths, inspect log excerpts, restore defaults. Restore resets graphics and controls for the active profile. Then use Play. |

Keyboard mappings use Enter or Space for Start, Backspace for Select, arrows for movement, K/L/J/I for Cross/Circle/Square/Triangle, Q/E for L1/R1 and 1/3 for L2/R2. Optional mouse shortcuts map left to Cross, middle to Start, right to Down and wheel to movement. F5 pauses, F6 toggles fast-forward, F10 captures and F11 switches display mode. Optional F1 loads and F2 saves the selected state. Avoid loading old states across camera changes or imports. Memory-card saves are the durable recovery path.

Everything personal stays in **local/**. Keep it when updating. Back up this directory separately. Automatic backups accumulate with each launch and import. Archive older copies manually. If a card is damaged, close Reforged and preserve the damaged file separately before restoring an exported copy. Invalid profile databases are archived with an .invalid suffix. Logs may contain private paths. Do not distribute local/.

## Maintenance

Run `python -m unittest discover -s tests` on a Windows desktop. GUI tests open temporary windows. Run `python src/launch.py "path/to/game.cue" --check` for the older CLI preflight with default BIOS and emulator paths. The CLI is a diagnostic tool with lighter build checks. Use the GUI for profiles. The optional Phase 0 metadata probe reads the BIN.

[Verification report](COMPATIBILITY.md) · [Changelog](../CHANGELOG.md) · [Phase 2](../ROADMAP.md) · [Enhancements](../patches/README.md) · [Architecture](ARCHITECTURE_DECISION.md)

The original launcher illustration was generated for this project. The archive excludes game material, emulator, firmware, camera patch, saves and machine configuration.
