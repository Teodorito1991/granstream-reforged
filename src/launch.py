"""Run a verified US disc with a dedicated DuckStation data root."""
import argparse
import hashlib
import os
from contextlib import contextmanager
if os.name == "nt":
    import msvcrt
else:
    import fcntl
from cards import Card, atomic
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = Path(os.environ.get("LOCALAPPDATA", ""))
DISC = "3900651978f15555ac44fecfd42e5d315dee207e18fc635ae814d22da1a7cda1"
BIOS = "71af94d1e47a68c11e8fdb9f8368040601514a42a5a399cda48c7d3bff1e99d3"
EXE = "duckstation-qt-x64-ReleaseLTCG.exe"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(cue):
    if cue.suffix.lower() != ".cue" or cue.stat().st_size > 4096:
        raise ValueError("Select the single-track USA .cue file.")
    match = re.fullmatch(
        r'\s*FILE[ \t]+"([^"\\/:\r\n]+\.bin)"[ \t]+BINARY[ \t]*\n'
        r'[ \t]*TRACK[ \t]+01[ \t]+MODE2/2352[ \t]*\n'
        r'[ \t]*INDEX[ \t]+01[ \t]+00:00:00\s*',
        cue.read_text(encoding="utf-8-sig"), re.I)
    if not match:
        raise ValueError("Unsupported CUE layout or external track path.")
    track = cue.with_name(match[1]).resolve(strict=True)
    if track.parent != cue.parent or track.stat().st_size != 581769552 or digest(track) != DISC:
        raise ValueError("Expected the verified SLUS-00597 USA track.")
    return track


def settings(bios, scale, aspect, pad=False):
    buttons = "Start Select Up Down Left Right Cross Circle Square Triangle L1 R1 L2 R2".split()
    sources = {"Keyboard": "Enter Backspace UpArrow DownArrow LeftArrow RightArrow K L J I Q E 1 3"}
    if pad:
        sources["SDL-0"] = "Start Back DPadUp DPadDown DPadLeft DPadRight A B X Y LeftShoulder RightShoulder +LeftTrigger +RightTrigger"
    mapping = "\n".join(f"{key} = {source}/{value}" for source, keys in sources.items()
                        for key, value in zip(buttons, keys.split(), strict=True))
    return f"""[Main]
SetupWizardIncomplete = false
DoubleClickTogglesFullscreen = false
AutoEnablePatches = false
ConfirmPowerOff = false
SaveStateOnExit = false
PauseOnFocusLoss = false

LoadDevicesFromSaveStates = false
FastForwardSpeed = 3.0

[InputSources]
SDL = true
SDLUsePersistentDeviceIdentifiers = false

[Hotkeys]
ToggleFastForward = Keyboard/F6
TogglePause = Keyboard/F5
Screenshot = Keyboard/F10
ToggleFullscreen = Keyboard/F11

[MemoryCards]
Card1Type = PerGameTitle
Card2Type = None

[BIOS]
SearchDirectory = {bios.parent}
PathNTSCU = {bios.name}

[GPU]
ResolutionScale = {scale}

[Display]
AspectRatio = {aspect}
ShowInputs = true
ShowFPS = true
ShowSpeed = true
ShowResolution = true

[Pad1]
Type = DigitalController
{mapping}
Start = Keyboard/Space
Macro1 = Pointer-0/MiddleButton
Macro1Sequence = Start 20 Start:0
Macro2 = Pointer-0/LeftButton
Macro2Sequence = Cross 12 Cross:0
Macro3 = Pointer-0/RightButton
Macro3Sequence = Down 12 Down:0
Macro4 = Pointer-0/WheelY+
Macro4Sequence = Up 24 Up:0
Macro5 = Pointer-0/WheelY-
Macro5Sequence = Down 24 Down:0
Macro6 = Pointer-0/WheelX+
Macro6Sequence = Left 24 Left:0
Macro7 = Pointer-0/WheelX-
Macro7Sequence = Right 24 Right:0

[Pad2]
Type = None

[Logging]
LogToFile = true
LogLevel = Verbose

[AutoUpdater]
CheckAtStartup = false
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cue", type=Path)
    parser.add_argument("--duckstation", type=Path, default=APP/"Programs"/"DuckStation"/EXE)
    parser.add_argument("--bios", type=Path, default=APP/"DuckStation"/"bios"/"ps-22a.bin")
    parser.add_argument("--scale", type=int, choices=(1, 2, 3, 4), default=1)
    parser.add_argument("--aspect", choices=("4:3", "Auto (Game Native)"), default="4:3")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--pad", action="store_true", help="Also enable the first SDL controller")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    exe, cue, bios, data = verify(args.cue, args.bios, args.duckstation)
    print("Verified SLUS-00597 and BIOS. Using", exe, flush=True)
    if args.check:
        return 0
    return play(exe, cue, data, settings(bios, args.scale, args.aspect, args.pad), args.fullscreen)


def verify(cue, bios, exe):
    cue = cue.resolve(strict=True)
    validate(cue)
    bios = bios.resolve(strict=True)
    if bios.stat().st_size != 524288 or digest(bios) != BIOS:
        raise ValueError("Reforged requires the verified ps-22a BIOS.")
    exe = exe.resolve(strict=True)
    if exe.suffix.lower() != ".exe" or b"-dataroot" not in exe.read_bytes():
        raise ValueError("DuckStation with -dataroot support required.")
    data = ROOT/"local"/"SLUS-00597"
    if data.resolve() != data or any(data in p.parents for p in (cue, bios, exe)):
        raise ValueError("Keep inputs outside the private runtime directory.")
    return exe, cue, bios, data


@contextmanager
def locked(data):
    data.mkdir(parents=True, exist_ok=True)
    with (data/"session.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("Profile busy. Close the other launcher first.") from error
        yield


def play(exe, cue, data, profile, fullscreen, resume=False, wide=False):
    with locked(data):
        override = data/"gamesettings"/"SLUS-00597.ini"
        toggle = b"[Patches]\nEnable = Reforged wide test\n"
        if override.exists() and override.read_bytes().strip() not in (b"", toggle.strip()):
            raise ValueError("Unexpected game override. Review private gamesettings first.")
        if wide and not wide_available(data):
            raise ValueError("The exact local 16:9 test patch is required.")
        if wide or override.exists():
            atomic(override, toggle if wide else b"")
        card = Card(data)
        card.prepare()
        card.backup()
        atomic(data/"settings.ini", profile.encode("utf-8"))
        state = data/"savestates/SLUS-00597_resume.sav"
        marker = data/"resume.info"
        previous = state.stat().st_mtime_ns if state.exists() else None
        marker.unlink(missing_ok=True)
        result = subprocess.call([exe, "-dataroot", data, "-batch", "-nogui", "-slowboot", *(["-resume"] if resume else []),
                                "-fullscreen" if fullscreen else "-nofullscreen", "--", cue])
        if not result and not wide and state.is_file() and state.stat().st_mtime_ns != previous:
            atomic(marker, str(state.stat().st_mtime_ns).encode())
        return result


def wide_available(data):
    path = data/"patches"/"SLUS-00597.cht"
    return (path.is_file() and path.stat().st_size < 1024 and
            hashlib.sha256(path.read_text(encoding="utf-8-sig").strip().encode()).hexdigest()
            == "b88f84521134ad7d57e9bf6a271d46fad06a1ff0493ac7272f4da446575afe42")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(f"Launch failed. {error}")
