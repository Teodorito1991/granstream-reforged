# Difficulty and cheat manifest

difficulty.json holds the difficulty presets, launcher-enforced challenges and opt-in RAM modifiers for SLUS-00597. The launcher reads it as trusted source. Profiles can only name entries that exist here. Optional requires and conflicts list other keys.

Modifier codes use GameShark notation: 30 and 80 writes, each optionally preceded by D0–D3 or E0–E3 conditions. src/difficulty.py compiles them for both backends:

- **Beetle PSX HW** reads `local/SLUS-00597/beetle/cheats/Beetle PSX HW/<cue name>.cht`. RetroArch looks only in a folder named after the core.
- **Mednafen** reads mednafen/cheats/psx.cht. Cheats must sit under a header with the disc's layout MD5, and each cheat is followed by a condition line that may be blank. Reforged replaces only lines tagged [Reforged] and keeps yours.

Codes write every frame. To limit a stat, use a D3 (greater than) condition. A bare 80 write refills the stat instead.

Codes change memory while the game runs. The disc image is never modified. No patch payloads or game data are included.
