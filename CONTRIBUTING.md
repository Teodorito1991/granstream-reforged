# Development and reporting

Use Windows x64 and a writable checkout. With Python 3.11+ including Tk, run these commands from the repository root.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python src/app.py
```

For Beetle PSX HW from source, place RetroArch 1.20.0 in the ignored retroarch directory beside src, with mednafen_psx_hw_libretro.dll in retroarch/cores. To use Mednafen from source, extract the official Windows x64 1.32.1 ZIP into the ignored mednafen directory directly beside src. Use a dedicated copy. The installer source pins the archive digest. Never add personal runtime files to Git.

## Installer build

Use Git for Windows and the .NET Framework x64 compiler. Review the staged tree first. The PowerShell script builds from an explicit allowlist in the Git index, so unstaged edits are left out. Run from a clean checkout.

```powershell
.\installer\build.ps1
Set-Location dist
.\Reforged-Setup-0.5.0-rc.1.exe --test
```

Test mode requires an empty destination named GranstreamReforged in the working directory. It downloads dependencies without touching Start. Inspect the resulting private runtime and check the archive for secrets. Publish a checksum alongside any installer. Test the normal interactive install on a disposable account before claiming full installation coverage.

## Reports

Include Windows version, backend version, selected profile, expected behavior and steps to reproduce. Strip personal information from log excerpts. Never attach game files, firmware, patch payloads, private keys or full memory cards. Keep patches focused and include regression tests. Please discuss proposed contributions with the maintainer first.
