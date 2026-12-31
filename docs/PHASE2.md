# Phase 2 · Playback and save verification

This candidate starts at v0.4.0, commit 3ec7c1f. GitHub already had both the originally requested v0.3.0 tag and a subsequent v0.4.0 release. The v0.2.0 DuckStation tests remain historical. The two current backends are Beetle PSX HW through RetroArch and standalone Mednafen.

## What was measured

On the exact [USA track](ENVIRONMENT.md), with SCPH-5501 firmware, a local libretro test frontend used the Windows x64 Beetle PSX HW build with SHA-256 `0f607e1f0c9c83e6e5ba41119b264f50682b80995ff9452383ccd935b722b26a`. It booted normally using software rendering, supplied controller events through the core's input callback and sampled the guest's 2 MiB system RAM. Only a copy of the memory card was supplied through SAVE_RAM. No gameplay patches, code injections, memory edits, overclock or speed modifiers were used. Debug frames, binary snapshots, disc data and test cards stay local.

The executable entry in the original [metadata probe](../tools/probe.py) is 0x80067258, with a 0x8e800-byte payload loaded at 0x80010000. Fields below are offsets from guest RAM base, sampled as little-endian 16-bit integers. They are observations for this revision and encounter, not general patch targets.

| Offset | Observation | Confidence and consequence |
|---|---|---|
| 0x0C0570 | 4096 at title, crystal and combat even with the core's wide hint | Historical projection lead only. The core can widen rendering without changing this word. |
| 0x0C0F02 | 0 in exploration, 3 at battle start, 2 after one depleted gauge | Matches LP in this battle. A permanent write could change defeat behavior. |
| 0x0C0F04 | 0 outside combat, 30 on entry, then 24, 18, 12, 6, 0 and 30 | Strong battle HP correlation. In one run the interval from 0 to refill was 80 core frames. Do not equate this with persistent HP. |
| 0x0C0F06 | 100 on battle entry and 60 after a healing cast | Matches battle MP. |
| 0x1C981E | 30 before loading, 100 after load and still 100 when battle MP reached 60 | Not a reliable live MP target. A field in the save block matches the surrounding memory. |
| 0x1C915C | 100 before loading and 250 after load. The status menu showed 250 GP | Candidate currency field. No purchase, boundary or rollover test. |
| 0x0BADF4 | 116 → 46 → 0 → 116 while the enemy gauge fell and refilled | Consistent with a display width. No proof this controls enemy health. |
| 0x1C9140, 0x1C9144, 0x1C9148 | All zero at the crystal. Changed to 256, 1, 1 during the guardian scene | Possible inventory flags. Equipment type, bit order and progression dependencies remain unresolved. |
| 0x095C98 | Zero in the loaded status sample, which showed zero defense | A single zero cannot identify a stat. No controlled armor swap. |

The initial leads include [published PS1 code notes](https://www.gamerevolution.com/guides/31242-granstream-saga-the-ps-cheats/xwp_curated_content) and the inherited v0.4 manifest. They disagree on the inventory labels. The actual tests used reads only. The [control reference](https://psxdatacenter.com/games/SLUS-00597.html) informed the input trials.

### Combat and timing

From a level-one crystal save the test drove the corridor, first guardian dialogue and battle. Different attacks coincided with losses of six and four HP. In one close-range sample consecutive four-point losses were 51 and 49 core frames apart. In a separate repeated Cross trial the enemy gauge candidate dropped on relative frames 24 and 80 and returned to full at 128. Camera distance and animation state differed. None of these intervals establishes a universal attack cooldown, input latency, AI rule or damage multiplier.

The repeatable route sampled frame 7967 at LP 3, HP 30 and MP 100. At 8242 HP was 18. At 8452 after a cast HP was 30 and battle MP 60. The inherited MP candidate remained 100. For that reason code drafts, stat caps and built-in RAM edits cannot auto-run. Story changes the available reaction time. Veteran and Nightmare constrain shortcuts. No preset claims an enemy AI or damage rebalance.

### Save persistence

The core exposed 131072 bytes of save memory. A copy of the level-one Wise Men's B1 card loaded from slot 1. An ordinary crystal save to empty slot 2 reported Saved. A new process booted from disc with this two-slot card, selected slot 2 and returned to the crystal. The resulting card matched the pre-load two-slot card byte for byte. The original source card hash remained unchanged. This validates the tested early route through the core. It does not validate every frontend or late-game save.

The card contained one 8192-byte block per save, directory names ending in granA and granB, and Shift-JIS titles identifying FILE01 and FILE02, location and level. The two blocks differed at offsets 21 and 689 only. A 24-byte window around the currency candidate matched a range containing block offset 1036. A second window around the non-battle MP candidate matched a range containing offset 562. The meaning of the second differing byte and any game-specific integrity fields are unknown. Reforged does not edit stats in card data. Directory checksums and card size cannot certify story progress.

## Rendering

The same B1 view, menu and first guardian battle were inspected independently with the software core at 4:3, 16:9 and 21:9. All nine raw samples were 350 × 240. The wider settings compressed the horizontal 3D projection and exposed the raised floor and more of the circular platform. The combatants remained visible in the sampled view. Menu and HUD elements retained their raw horizontal footprint. After presentation at a wider ratio, those layers stretch. This agrees with the [core option description](https://github.com/libretro/beetle-psx-libretro/blob/master/libretro_core_options.h). The historic [disc-specific patch](https://forums.pcsx2.net/Thread-PSOne-Widescreen-Patches?page=128) was not combined with the core hint.

Faithful uses 4:3, 8× internal resolution, bilinear filtering, PGXP memory correction and native CPU/GTE timing. Crisp sprites requests the core's sprite filter exclusion. It does not reproject HUDs, detect films or correct aspect ratio. Use 4:3 for those. Neither ultrawide culling across the game nor movie correctness is established. Higher internal resolution does not increase simulation rate. The [Beetle documentation](https://docs.libretro.com/library/beetle_psx_hw/) and option definitions distinguish CPU scaling from presentation. No forced high-FPS patch was added. Existing overclock presets remain opt-in for new profiles.

## Reproducing the probe

Use Windows x64 Python and your own verified disc, BIOS, exact tested DLL and a copied card with the initial level-one B1 save in slot 1, facing the crystal before the guardian. The tool rejects an unknown core build because it uses the native libretro API. The main launcher separately checks the installed frontend and required core option names. A matching name is a compatibility check, not proof of identical semantics on future nightlies.

```powershell
python tools/session_probe.py "retroarch/cores/mednafen_psx_hw_libretro.dll" "path/game.cue" "path/scph5501.bin" "path/copy.mcd" --battle
```

Omit --battle for a menu sample. Use --aspect 16:9 or --aspect 21:9 for an alternate core hint. The tool runs fixed input timings and reports selected counters as JSON lines. Stage names describe intended checkpoints. A differently positioned player or different timing can miss them. Compare the readings before drawing conclusions. A temporary folder holds the staged BIOS and private runtime data. The tool does not write a save to the original path.

## Release evidence and limits

- All 76 inherited tests passed before edits. The revised suite covers both adapters, practice cleanup on success and failure, named preset reset, conflicts, manifest identity, sprite filtering, migration and save history. The old assertion requiring automatic writes from a profile was replaced with a no-write regression. Offline compiler tests remain.
- The online installer was exercised with --test. The test path skips Start menu registration and automatic first launch. A real 175-frame muted RetroArch 1.20.0 Vulkan run initialized the US BIOS and wrote SRAM to the temporary practice folder. The folder disappeared on exit. RetroArch warned about newer VFS versions and unavailable rumble. The core still initialized. This was a boot test, not a graphics benchmark.
- Standalone Mednafen 1.32.1 opened the private practice home, initialized North American PSX video and created private backups. The timed test intentionally stopped the child after seven seconds. The launcher reported the nonzero exit, cleaned up and preserved the card. Normal Mednafen shutdown, physical slow-motion keys, shader appearance, sprite filtering quality, physical controllers and sustained 8× performance remain manual checks on this candidate.
- No second-PC installation, full campaign, endgame progression, native port or region other than the verified US disc is claimed.

## Native execution track

[PS1Recomp](https://github.com/PS1Recomp/ps1-recomp) translates MIPS into C++ with a separate hardware runtime. Its [BIOS card-search work](https://github.com/PS1Recomp/ps1-recomp/commit/49c4a5164149a0b0eeaf1299f7cffa56d5ee1df1) is directly relevant to Data Load. [PSXRecomp](https://github.com/RetroPortingToolKit/psxrecomp) describes native execution with fallback when guest code changes. Its [widescreen draw ordering change](https://github.com/RetroPortingToolKit/psxrecomp/commit/d41e33ef4f8c36b70d79369f9742b8e7dbb050aa) illustrates why rendering parity requires runtime work. Neither project was built or validated with this disc here. The next experiment should use a separate private build, trace executable transitions, and compare BIOS boot, film playback, card search, guardian timing and return to exploration against the same recorded inputs. Keep generated game code and assets out of the public tree.

## HD Eon

This local experiment uses a modified Beetle PSX HW build based on b4ec581. It changes Eon's head in exploration, and in battle with the newer core described under [Battle support](#battle-support). The replacement can revert to the original when the camera fit fails. The custom core runs the interpreter and requires Vulkan. Long sessions and other hardware are unverified.

If you already have the private prototype, copy `battle/mednafen_psx_hw_libretro.dll` and `model/eon_head.bin` side by side into `local/eon/` under the launcher. The older DLL at the prototype root supports exploration only. Keep the standard RetroArch installation intact. Both files must match the SHA-256 values in `src/beetle.py` before the launcher stages either one. No prototype scripts run. The installer and repository omit both files and all test states and captures.

Use **Play** with Beetle and the Faithful preset. With the verified pack, HD Eon defaults on for new and existing profiles. It uses the regular card. Savestates, logs and core settings are separate under `local/SLUS-00597/beetle-hd/`. Press **B** to compare. The HD renderer uses native CPU timing with supersampling off. Original graphics, OpenGL, texture dumping and texture replacement select the standard core. Mednafen stays independent. Incomplete or unrecognized packs stop HD launch. Disable **Graphics → Advanced HD → HD Eon** to resume stock Play.

The integrated Play path loaded a private field state and logged 79 replacement frames in an 80-frame run. The public source patch applied to a clean upstream checkout and compiled all 130 translation units with MSVC.

Three paired runs using private states compared the same custom core with replacement disabled and enabled. At 960 × 720, the changed regions measured 55 × 78, 45 × 63 and 124 × 154 pixels. The enabled runs reported 7, 7 and 28 frames with replacement respectively. The third run also logged one fallback frame. This checks rendering, not sustained speed or controller behavior.

### Battle support

The battle model is separate: 13 parts, with one version for each of eight armours. In all eight the head is part 1, built from the same 89 polygons or an 83-polygon subset, in nearly the same position as the exploration head. The renderer recognizes those polygons by fingerprint, including the ten textured ones, and draws the unchanged local model with a small offset. None of the other 182 model parts checked shares a fingerprint. The source holds hashes only, no game geometry.

The original head stays when the fit exceeds two pixels, when the game draws it see-through, or when the model file is damaged. Loading a state or resetting discards earlier matrices, so one original frame can follow.

Results on one PC (RTX 5080), using private states from the game's own demo:

| Check | Result |
|---|---|
| Exploration into battle, 1,500 frames | Battle: 1,164 frames replaced, none original. Exploration: 83 replaced, 1 original after the state load |
| v0.5.1 launcher with rebuilt core, three private states | 79 HD exploration frames and 357 HD battle frames. One battle frame used the original after loading a state. |
| Toggling with B in battle | Switched each time |
| 10 state reloads in battle | One original frame after each |
| Picture comparison, 8 battle and 6 exploration frames | Changes only around the head |
| Speed in battle, uncapped | About 4.2 to 5.2 ms a frame |
| Normal Play with a temporary home and pack copy | 149 of 149 battle frames replaced |

The grey edge beside the jaw and neck came from the model's darker skin shading. The renderer now blends skin behind the face towards the original head's colour. The model file is unchanged.

Only one armour and one enemy were seen live. The other armours match by data. No sampled battle frame had an object pass in front of the head. Magic that tints or fades Eon, bosses, story battles, long play and controllers are untested.

To use it, replace `local/eon/mednafen_psx_hw_libretro.dll` with a build from [renderer](../renderer/README.md). Keep `eon_head.bin`. The launcher still accepts the first core.
