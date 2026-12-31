> Phase 0 archive. See the Phase 1 [verification report](../docs/COMPATIBILITY.md) for updated findings.

# Cold-boot regression procedure

1. Close other test sessions. Record build, CPU/GPU, controller, UTC time and file hashes using Get-FileHash on the CUE, BIN, BIOS and global settings.ini. Match [Environment](../docs/ENVIRONMENT.md). Check that the isolated gamesettings, patches and cheats folders have no overrides. Back up existing private cards before testing. Use a fresh checkout for a blank card.
2. Follow README validation and probe commands. Expect SLUS_005.97 and PC 0x80067258. Run default launch, leave the BIOS sequence intact and keep the game focused. Check local/SLUS-00597/duckstation.log for NTSC-U, BIOS 2.2, matching entry point and private slot 1. Copy the log under local before relaunching.
3. Watch the publisher sequence, opening text, title and idle demo. Record scale, active dimensions, FPS, VPS and speed separately at each transition. Listen for interruptions and sync. Check for a centered 4:3 picture. Changing source resolution is expected.
4. At the blinking Start prompt hold Enter briefly. Record whether the menu opens. Test arrows, K and L. Repeat with --pad and DualSense Options, D-pad and face buttons. Distinguish idle DEMO from controlled play. Test reconnection. Stop this step if input fails and preserve the log.
5. Enter a new game and record movement, dialogue, first scene load and battle. At a real save point use a free slot on the private card. Wait for writes to finish, quit and cold boot. Load the slot and compare location, inventory and time. Never overwrite an occupied save. Card detection, sector writes and save states do not pass this test.
6. Repeat at --scale 2, then 3 and 4 individually. Test --fullscreen separately. Record visible differences and performance using the same scenes. Return to baseline between changes.
7. Quit normally. Compare all four hashes again, flag any differences, and record pass, fail or untested for each step. Run the unit suite and git status --ignored --short. Keep raw logs private.
