**[Current verification report for v0.5.0-rc.1](PHASE2.md)**

> Historical report for the retired DuckStation backend. Its results do not apply to Beetle PSX HW or Mednafen.

# Phase 1 verification · SLUS-00597

Scope is the local Windows x64 setup, DuckStation 0.1-13474-gc3d9e030c, D3D11 and US BIOS 2.2 A. Desktop adapter SHA-256 for the executable is 532fa45443a828adae32a08eaeac4dd27e9ad56395d8018ced0d3a71a2b34dd0. See [disc identity](ENVIRONMENT.md). Phase 0 research and baseline notes are historical.

## Input and persistence

Phase 0 pad mode replaced the keyboard source. This explained a missing keyboard fallback in that profile. The exact cause of the earlier unresponsive keyboard-only attempt remains uncertain. Short injected taps did not reliably reach Qt. The revised INI uses repeated Start keys for Keyboard/Enter, SDL-0/Start and Keyboard/Space on digital port 1. SDL is enabled with persistent identifiers disabled. The isolated settings file retained the mappings and the overlay responded. The player confirmed both physical Enter and Options registered Start and reported playable controls. The log recorded SDL-0 DualSense disconnect and reconnect, and the player confirmed controls worked afterward. No separate proof of every key, Bluetooth transport or second controller.

The interactive test used timed mouse inputs for New Game, movement, dialogue, the tea set and the first green crystal. The game confirmed Saved in a free slot. The 131072-byte private card contained BISLUS-00597granA. A new process cold-booted without a state, loaded slot 1 via Data Load and returned to the Wise Men's B1 crystal at level 1. Movement worked after load. The card hash remained unchanged through subsequent tests. Accelerated play and idle time affect the in-game timer. The player confirmed clear synchronized intro sound. Later audio is unverified.

## Rendering and presentation

| Test | Observation | Boundary |
|---|---|---|
| Original 1× | GUI Play started DuckStation with unscaled dithering, nearest sampling and SDL-0. Entry point 0x80067258. Returned to Home and persisted 66 seconds. | Includes startup and idle time. |
| 2× custom | 2048×1024 framebuffer, scaled dithering and bilinear without edge blending. Loaded the prior exit state and reached game entry. | Boot sample only. |
| Enhanced 4× plus wide and sharpen | Active patch count one, scaled dithering, simple-sharpen compiled. Observed 1280×960 internal rendering and about 59.83 VPS at 100% in the early area and first encounter. | Framebuffer and content dimensions differ. Sharpening produced visible halos. |
| 8× Remastered | 8192×4096 framebuffer, JINC2 without edge blending and true color. Fullscreen window matched 5120×2160 desktop. Boot samples near 59.94 VPS. | Exited during BIOS. No sustained 8× combat benchmark. Exclusive control disabled in configuration. Presentation mode not traced at OS level. |

PGXP geometry and texture correction were present in the enhanced configuration retained by DuckStation. No isolated quantitative jitter comparison. Sampled VPS measures emulation speed, not unique animation frames. No blanket performance claim. The 8× exit produced a resume state that loaded in another process. Windowed close did not consistently refresh it. The launcher checks the timestamp against a fresh marker, ignores wide sessions for automatic resume and falls back to the card. Test states were set aside.

### Wide camera

Compared with the 4:3 save area, more of the right-hand pillar and raised floor were visible and the floor circle remained round. Room boundaries showed black areas. The approaching guardian, close-up and battle transition rendered. Both combatants stayed visible during the sampled pullback, with the life bars at the lower edges. HUD orbs, menus, some logos and dialogue stretched horizontally. The 24-bit publisher sequence retained 4:3. Later movies, camera cuts and off-screen culling need broader coverage. There is no verified ultrawide correction. Use 4:3 for the intended proportions.

## Regression scope

20 tests cover layout, invalid paths, mock launch arguments, locks, settings, dependencies, patch guards, clean wizard and recovery, profile portability, persistence and synthetic card round trips. Desktop checks compare requested panel sizes against available space at 910×620, 1100×690 and 1340×760. Home and Graphics also received visual inspection. Invalid setup used a missing path. Wizard success and the session counter test use test doubles. Real Play separately exercised verification and the emulator process. F-key action bindings were checked against source and generated configuration. Physical F-key behavior, real screenshot creation, state shortcuts and full playthrough remain manual. The final BIN, CUE, BIOS and global settings hashes matched preflight.

## Implementation references

DuckStation revision [settings](https://github.com/stenzek/duckstation/blob/c3d9e030c/src/core/settings.cpp), [hotkeys](https://github.com/stenzek/duckstation/blob/c3d9e030c/src/core/hotkeys.cpp), [Qt host](https://github.com/stenzek/duckstation/blob/c3d9e030c/src/duckstation-qt/qthost.cpp), [input manager](https://github.com/stenzek/duckstation/blob/c3d9e030c/src/util/input_manager.cpp) and [memory card format](https://github.com/stenzek/duckstation/blob/c3d9e030c/src/core/memory_card_image.cpp). Early-route references included [RStone](https://gamefaqs.gamespot.com/ps/197486-the-granstream-saga/faqs/3927) and a [walkthrough](https://www.neoseeker.com/granstream/faqs/45911-saga-b.html). See the [camera source and limitations](../patches/README.md).
