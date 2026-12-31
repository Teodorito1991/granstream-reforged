# Third-party notices

Setup contains the launcher source, original generated sky illustration, an original Slang shader, the difficulty manifest and instructions. It fetches these packages directly from their publishers on the installing machine. Exact URLs and SHA-256 values are in [Setup.cs](https://github.com/Teodorito1991/granstream-reforged/blob/main/installer/Setup.cs). None of them is modified or redistributed by this project. Preserve upstream notices.

| Package | Source and notices |
|---|---|
| CPython 3.12.16 with Tk | [Astral Python Build Standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215), [Python licenses](https://docs.python.org/3/license.html) and included runtime notices |
| Pillow 13.0.0 | [PyPI distribution](https://pypi.org/project/pillow/13.0.0/) and wheel license files |
| Mednafen 1.32.1 | GPL v2. [Official downloads and corresponding source](https://mednafen.github.io/releases/), included COPYING and documentation |
| RetroArch 1.20.0 | GPL v3. [Source for this version](https://github.com/libretro/RetroArch/tree/v1.20.0), [license](https://github.com/libretro/RetroArch/blob/v1.20.0/COPYING), [binaries](https://buildbot.libretro.com/stable/1.20.0/windows/x86_64/). The archive also contains assets, shaders and controller profiles under their own licenses. |
| Beetle PSX HW (mednafen_psx_hw_libretro) | GPL v2. [Source](https://github.com/libretro/beetle-psx-libretro), [license](https://github.com/libretro/beetle-psx-libretro/blob/master/COPYING). A libretro port of Mednafen's PlayStation module, installed from the rolling [nightly builds](https://buildbot.libretro.com/nightly/windows/x86_64/latest/). |
| 7-Zip 24.09 (7zr.exe) | LGPL v2.1 or later, with some BSD-licensed code. [Project and source](https://github.com/ip7z/7zip/releases/tag/24.09). Used once to unpack RetroArch, then deleted. |
| Optional Real-ESRGAN (ncnn Vulkan) | [Project and license](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan). Supplied independently by the player. |

## GPL components

RetroArch, Beetle PSX HW and Mednafen are free software. You may run, study, share and change them under the GNU General Public License: [version 2](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html) for Mednafen and Beetle PSX HW, [version 3](https://www.gnu.org/licenses/gpl-3.0.html) for RetroArch. They come without any warranty. Reforged starts them as separate programs. Anyone who redistributes an installed folder must also meet these licenses, including the offer of corresponding source.

RetroArch and Libretro are projects of the Libretro team. Reforged is not endorsed by them.

Game names and trademarks belong to their respective owners. Reforged has no affiliation with the publishers or emulator teams. The repository excludes disc data, BIOS images, game assets, dumped or upscaled textures and save files.
