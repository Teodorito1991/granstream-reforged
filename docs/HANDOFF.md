# Handoff · HD Eon in battle

Branch `renderer-battle-support`, based on v0.5.0 (bcd6118). Integrated in v0.5.1. The model and both core binaries stay private.

**Done:** battle head replacement, jaw edge fix, see-through and state-load fallbacks, repeatable builds, launcher support for both cores, 13 new tests. Results and limits are in [Phase 2](PHASE2.md#battle-support).

**Changed:** `renderer/reforged-head.patch`, `renderer/build.py`, `src/beetle.py` (`EON_PACK`), `src/profiles.py` (status note), `tests/test_renderer.py`, `tests/test_eon.py`, docs.

**Private, ignored by Git:** the new core is `extracted/remaster/battle/mednafen_psx_hw_libretro.dll`. The first core and the model are untouched. Copy the new core into `local/eon/` to use it in Play.

**Next**
1. Play real battles: other armours, a boss, magic, and an enemy or weapon passing in front of the head.
2. If magic tints Eon, add battle colours. The renderer assumes they never change, which held in five snapshots of one fight.
3. Replace the remaining exploration parts and check the joints before starting on the battle body.
