# Enhancement contract · v0.5.0-rc.2

The trusted difficulty.json manifest pins schema, disc serial, exact track SHA-256 and supported backends. Challenge dependencies and modifier exclusions are checked by difficulty.py. profiles.resolve produces a copy of the active settings and a list of explanations. Both the launch path and Effective settings use this resolver. Review [the runtime evidence](../docs/PHASE2.md) before changing any gameplay policy.

| Category | Behavior |
|---|---|
| Stable controls | Reaction time is an optional hold control. The allowed speeds are 25%, 50%, 75% and 100% (off). Native-speed challenges suppress it and reset emulated CPU and GTE timing. Crystal-only rules remove state and rewind shortcuts. |
| Compatibility | Mednafen uses its own arguments. Beetle requires the tested RetroArch executable and expected option keys in the DLL. Texture tracking is paused without Vulkan. Turning PGXP off suppresses its dependent settings. |
| Experimental | Widescreen, overclocks, sprite filtering exclusion, replacement textures and post-processing require further scene tests. These options can be disabled. |
| Unverified | Personal codes, caps and built-in GameShark entries are draft data only. Both automatic execution paths are disabled. The offline compilers remain available for validation tests. |

Imported legacy selections can still be inspected and exported. Normal and Practice launches remove all RAM write requests from the effective copy. RetroArch uses an empty cheat path with automatic application disabled. Mednafen starts with cheats disabled. Existing personal files are preserved. Manually loading external codes outside Reforged bypasses these safeguards.

Use Difficulty → Original gameplay to return to stock graphics, timing, controls assistance and balance. Undo restores one prior edit in memory. Keep separate memory-card backups when moving between releases.
