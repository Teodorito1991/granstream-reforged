"""Adapter for a private Windows Mednafen 1.32.1 installation."""
from pathlib import Path
import os
import subprocess
import time
import launch
import cards

BIOS = '11052b6499e466bbf0a709b1f9cb6834a9418e66680387912451e971cf8a1fef'
EXE = '4ac5560a1f0f23de7e86cb8d3550ad06ec327242f7622852da09cafbf3a15bdf'
PROGRAM = launch.ROOT/'mednafen'/'mednafen.exe'


def selected(paths):
    return Path(paths[2]).name.lower() == 'mednafen.exe'


def verify(paths, data):
    cue, bios, exe = (Path(s).expanduser().resolve(strict=True) for s in paths)
    launch.validate(cue)
    if launch.digest(bios) != BIOS:
        raise ValueError('Mednafen needs your North American SCPH-5501 BIOS.')
    if exe != PROGRAM or launch.digest(exe) != EXE:
        raise ValueError('Use the private Mednafen 1.32.1 from Reforged Setup.')
    if data.resolve() != data or any(data in f.parents for f in (cue,bios)):
        raise ValueError('Keep game files outside the private runtime.')
    return exe,cue,bios,data


def card(data):
    return cards.Card(data,med=True)


def arguments(exe,cue,bios,data,p):
    return [exe,'-psx.bios_na',bios,'-filesys.path_sav',card(data).path.parent,
            '-filesys.fname_sav','Reforged.%x','-psx.input.port1.memcard','1',
            '-psx.input.port2.memcard','0','-filesys.path_snap',data/'screenshots',
            '-psx.xscale','3','-psx.yscale','3','-psx.stretch','aspect',
            '-psx.videoip','0','-video.fs',str(int(p['fullscreen'])),
            '-ffspeed',str(p['speed']),cue]


def run(exe,cue,bios,data,p):
    with launch.locked(data):
        slot=card(data)
        slot.prepare()
        slot.backup()
        (data/'screenshots').mkdir(exist_ok=True)
        cfg=exe.parent/'mednafen.cfg'
        if not cfg.exists():
            keys=dict(start=40,select=42,up=82,down=81,left=80,right=79,
                      cross=14,circle=15,square=13,triangle=12,l1=20,r1=8,l2=30,r2=32)
            with cfg.open('x',encoding='ascii') as f:
                for name,code in keys.items():
                    f.write(f'psx.input.port1.gamepad.{name} keyboard 0x0 {code}\n')
        start=time.monotonic()
        env=dict(os.environ,MEDNAFEN_HOME=str(exe.parent))
        env.pop('HOME',None)
        with (exe.parent/'session.log').open('wb') as output:
            result=subprocess.call(arguments(exe,cue,bios,data,p),cwd=exe.parent,
                                   env=env,stdout=output,stderr=subprocess.STDOUT)
        log=(exe.parent/'session.log').read_text(errors='replace')
        if not log and (exe.parent/'stdout.txt').exists():
            log=(exe.parent/'stdout.txt').read_text(errors='replace')
            (exe.parent/'session.log').write_text(log,encoding='utf-8')
        if result or 'Using module: psx' not in log or 'Initializing video' not in log:
            raise ValueError('Mednafen startup failed. See Diagnostics.')
        cards.read(slot.path)
        return round(time.monotonic()-start)
