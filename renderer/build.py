"""Build the prototype core with Visual Studio. Usage: python build.py [out.dll]"""
import re,subprocess,sys,os,json,concurrent.futures as cf
from pathlib import Path
H=Path(__file__).resolve().parent; B=H/'beetle'; O=H/'obj'; O.mkdir(exist_ok=True)
VS=[p for p in (r'C:\Program Files\Microsoft Visual Studio\2022\Community',r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools') if Path(p).exists()][0]

if VS:
    out=subprocess.run(f'cmd /s /c ""{VS}\\VC\\Auxiliary\\Build\\vcvars64.bat" >nul && set"',capture_output=True,text=True).stdout
    E=dict(l.split('=',1) for l in out.splitlines() if '=' in l and not l.startswith('='))

V={'CORE_DIR':'.','DEPS_DIR':'./deps','LIBRETRO_COMM_DIR':'./libretro-common','MEDNAFEN_DIR':'./mednafen','CORE_EMU_DIR':'./mednafen/psx','CDROM_DIR':'./mednafen/cdrom'}
t='\n'.join(l for l in (B/'Makefile.common').read_text().splitlines() if not l.strip().startswith('#'))
src=[re.sub(r'\$\((\w+)\)',lambda m:V.get(m[1],'?'),s) for s in re.findall(r'(\$\(\w+\)/[\w./-]+\.c)\b',t)]
bad=('lightning/','lightrec/','glsym','rglgen','rhi_lib_gl','deko3d','metal','d3d','rhi_dump','tt_trace','switch_code')
src=sorted({os.path.normpath(s) for s in [*src,'./remaster/remaster.c'] if not any(b in s for b in bad)})
F='''/nologo /Brepro /c /std:c17 /I../compat /D__ORDER_LITTLE_ENDIAN__=1234 /D__ORDER_BIG_ENDIAN__=4321 /D__BYTE_ORDER__=1234 /O2 /MD /DNDEBUG /FS /utf-8 /w /I. /Imednafen /Imednafen/include /Ilibretro-common/include /Iinclude /DHAVE_VULKAN /DHAVE_HW
/DHAVE_PBP /DWANT_THREADING /DHAVE_THREADS /DNEED_DEINTERLACER /DARCH_X86 /DWANT_32BPP /DNEED_CD /DHAVE_CHD /DHAVE_RCHD /DHAVE_RCHD_DEFLATE /DHAVE_RCHD_LZMA /DHAVE_RCHD_FLAC
/DHAVE_RCHD_ZSTD /DHAVE_RFLAC /DHAVE_RZSTD /DTEXTURE_DUMPING_ENABLED /DHAVE_RPNG /DHAVE_RJPEG /DHAVE_RBMP /DHAVE_RTGA /DHAVE_RWEBP /DHAVE_RDDS /DHAVE_CDROM
/DMEDNAFEN_VERSION_NUMERIC=9386 /DSTDC_HEADERS /D__STDC_LIMIT_MACROS /D__LIBRETRO__ /D_LOW_ACCURACY_ /D__STDC_CONSTANT_MACROS /D_CRT_SECURE_NO_WARNINGS /D_CRT_NONSTDC_NO_DEPRECATE /DNOMINMAX
/DWINAPI_FAMILY=WINAPI_FAMILY_DESKTOP_APP /DGIT_VERSION="b4ec581-reforged"'''.split()
hdr=max(p.stat().st_mtime for p in [*B.glob('mednafen/**/*.h'),*B.glob('rhi/*.h'),*B.glob('*.h'),*B.glob('remaster/*.h'),*B.glob('pgxp/*.h'),Path(__file__)])
cl=subprocess.run('where cl',shell=True,env=E,capture_output=True,text=True).stdout.splitlines()[0]
def cc(s):
    o=O/(s.replace('\\','_')[:-2]+'.obj')
    if o.exists() and o.stat().st_mtime>max(hdr,(B/s).stat().st_mtime): return s,0,''
    r=subprocess.run([cl,*F,'/Fo'+str(o),s],cwd=B,env=E,capture_output=True,text=True,errors='replace')
    if r.returncode: o.unlink(missing_ok=True)
    return s,r.returncode,r.stdout+r.stderr
with cf.ThreadPoolExecutor(max(2,os.cpu_count()//2)) as ex: R=list(ex.map(cc,src))
fail=[r for r in R if r[1]]; print(len(src),'files,',len(fail),'failed')
for s,_,l in fail[:40]: print('==',s); print('\n'.join([x for x in l.splitlines() if 'error' in x][:4]))
if fail: sys.exit(1)
out=Path(sys.argv[1] if len(sys.argv)>1 else H/'mednafen_psx_hw_libretro.dll').resolve()
rsp=O/'link.rsp'; rsp.write_text('\n'.join(f'"{O/(s.replace(chr(92),"_")[:-2]+".obj")}"' for s in src))
defs=O/'x.def'; defs.write_text('EXPORTS\n'+'\n'.join(sorted(set(re.findall(r'\b(retro_\w+)\s*\(',(B/'libretro-common/include/libretro.h').read_text().split('retro_set_environment')[-1])))) if False else 'EXPORTS\n'+'\n'.join('''retro_set_environment retro_set_video_refresh retro_set_audio_sample retro_set_audio_sample_batch retro_set_input_poll retro_set_input_state retro_init retro_deinit retro_api_version retro_get_system_info retro_get_system_av_info retro_set_controller_port_device retro_reset retro_run retro_serialize_size retro_serialize retro_unserialize retro_cheat_reset retro_cheat_set retro_load_game retro_load_game_special retro_unload_game retro_get_region retro_get_memory_data retro_get_memory_size'''.split()))
r=subprocess.run(['link.exe' if False else str(Path(cl).with_name('link.exe')),'/nologo','/Brepro','/DLL','/OUT:'+str(out),'/DEF:'+str(defs),'@'+str(rsp),'kernel32.lib','user32.lib','gdi32.lib','advapi32.lib','winmm.lib','opengl32.lib','shell32.lib','ole32.lib','ws2_32.lib'],env=E,capture_output=True,text=True,errors='replace')
print('\n'.join(r.stdout.splitlines()[:30]),r.stderr); print('link',r.returncode,out); sys.exit(r.returncode)
