# Environment · 31 December 2026

Windows x64. Existing Git 2.56.0.windows.2 and Python 3.15.1. No SDK, external packages, emulator, game files or firmware installed. The executable under %LOCALAPPDATA%/Programs/DuckStation is duckstation-qt-x64-ReleaseLTCG.exe, version 0.1-13474-gc3d9e030c dev. The existing firmware under %LOCALAPPDATA%/DuckStation/bios is ps-22a.bin. Other firmware in the disc directory's bios subfolder was left alone.

Original pair, stem “Granstream Saga, The”. CUE specifies one BINARY track, MODE2/2352, index 01 at 00:00:00. DuckStation discdb.yaml agrees on track length and MD5. Its gamedb.yaml lists the US release as 1998-06-30, English, digital pad, one player, one save block. The emulator independently identified NTSC-U/C, SLUS-00597 and BIOS v2.2 A (SCPH-1001 family).

| File | Bytes | SHA-256 | MD5 |
|---|---:|---|---|
| BIN | 581769552 | 3900651978f15555ac44fecfd42e5d315dee207e18fc635ae814d22da1a7cda1 | 61752ed6c3465c29cac84a8cc8642228 |
| CUE | 86 | 5b490697e637176f4957c782a537971c7a2fd23bb2fbb12d84ca1c17e26ecddc | 26c0bda61ad87a746119b5c7d899971c |
| BIOS | 524288 | 71af94d1e47a68c11e8fdb9f8368040601514a42a5a399cda48c7d3bff1e99d3 | 924e392ed05558ffdb115408c263dccf |

Global settings.ini preflight digest retained privately. Use Get-FileHash before and after each run. Private paths and device identifiers may appear in local logs. Never upload the working tree or logs wholesale.

## Read-only probe

SYSTEM.CNF names SLUS_005.97. PS-X EXE length 585728, initial PC 0x80067258, GP 0, text load 0x80010000, payload 0x8e800. PC matches the emulator log. Root entries include STR.EXE, STR2.EXE, ENDING.EXE and 1S through 5S. Directory names establish presence only. Loading order, overlays and compression have not been traced. The probe reads metadata into memory and writes no disc content.
