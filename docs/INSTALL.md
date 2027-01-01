# Installation and recovery

See [Asset lab](DEV6.md) for private pack compatibility and texture staging.

## Fresh installation

Download the unsigned installer from [GitHub Releases](https://github.com/Teodorito1991/granstream-reforged/releases/tag/v0.6.0). Compare the output of `Get-FileHash .\Reforged-Setup-0.6.0.exe -Algorithm SHA256` with SHA256SUMS.txt before running it. Stop if they differ.

Use a 64-bit Windows 10 or 11 installation with .NET Framework 4.8, Windows tar.exe, a Vulkan or OpenGL driver and internet access to GitHub, files.pythonhosted.org, mednafen.github.io and buildbot.libretro.com. Allow about 2 GB of free space during setup. Setup installs under **%LOCALAPPDATA%\Programs\GranstreamReforged** and creates **Granstream Reforged** in Start. No global PATH edit or administrator install is required. Launch Reforged.cmd from the folder if shortcut creation fails.

Setup checks a pinned SHA-256 for every dependency except the Beetle PSX HW core. Libretro publishes that core as a rolling build with no fixed digest, so Setup compares it with the CRC-32 in the publisher's index and prints its SHA-256. This detects damaged downloads. Trust in the publisher rests on HTTPS.

Each download is tried three times. If RetroArch or the core fails, Setup still installs Mednafen and says so. On any other error, check connectivity and the current release page. Do not bypass the checks. Setup removes its temporary Reforged- folder on success and on failure, and prints the path if Windows keeps a file locked.

## Files and troubleshooting

- The USA disc must match the [track digest and layout](ENVIRONMENT.md). Select the CUE, not the BIN. A different region, multiple tracks or a renamed track missing from the sheet will fail.
- Mednafen requires the [North American BIOS](https://mednafen.github.io/documentation/psx.html) with SHA-256 `11052b6499e466bbf0a709b1f9cb6834a9418e66680387912451e971cf8a1fef`. Do not rename a different BIOS to match.
- No controller response? Focus the game. Try Enter, arrows and K. For Mednafen, press Alt + Shift + 1 and follow the prompts. Remaps live in mednafen/mednafen.cfg. RetroArch configures common gamepads itself.
- No save? Check the active backend. A blank card has no usable save. Mednafen uses local/SLUS-00597/medcards/Reforged.0.mcr. Beetle PSX HW uses local/SLUS-00597/beetlecards. Backups are kept per backend in local/SLUS-00597/backups. v0.3.0 could leave Beetle saves in beetlecards/Beetle PSX HW. The launcher adopts them if the current card has no progress. If both have different progress the older copy appears in Backup history. For DuckStation cards see [the migration note](DUCKSTATION.md). Save states are not interchangeable. Use raw card export and import for migration.
- Wrong image or crash? Restore defaults, use a window, and inspect Diagnostics. Mednafen logs are in mednafen and RetroArch logs in local/SLUS-00597/beetle/logs. Redact paths and device details before reporting issues.

## Upgrade or uninstall

The installer refuses to overwrite an existing folder or shortcut. Close both programs. Export each card and portable profile to a separate safe location. Archive the entire old installation including local, mednafen and retroarch. Rename the old folder and remove its Start menu shortcut before installing a new copy. Import settings and saves into the matching backend. Confirm Data Load before discarding the archive.

For removal, back up your data, close the application, then remove the installation folder and its Start menu shortcut. There is no system service or automatic updater.

## Verification scope

See [the backend report](PHASE2.md) for backend tests and limitations. The launcher checks the 1.20.0 x64 RetroArch executable supplied by Setup and looks for required option names in the rolling Beetle core. Choose Mednafen if the build check fails.

The rest of this section describes v0.2.0. The [changelog](../CHANGELOG.md) lists what was checked since.

The test-mode installer downloaded and verified all three dependencies, unpacked them and tested Tk and Pillow. The isolated installed runtime opened the setup page and initialized real US disc emulation, OpenGL and audio on Windows. The direct Mednafen test reached the opening sequence. A separate configuration test verified the private base path and recognition of 14 keyboard bindings. The 22 automated tests include mock backend calls and UI layouts. Test mode skips the Start shortcut and automatic launch. Full Mednafen gameplay, controller remapping, card transfer in game, long sessions and a clean second PC still need validation.
