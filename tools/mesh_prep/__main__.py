"""Host Python CLI for offline Blender mesh cleanup and triangle-budget reporting."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from . import find_blender

HERE = Path(__file__).resolve().parent
WORKER = HERE / 'blender_worker.py'
SYNTHETIC = HERE / 'synthetic_prop.py'


def run_blender(script, script_args, blender_exe=None):
    exe = find_blender(blender_exe)
    if not exe:
        raise FileNotFoundError(
            'Blender executable not found. Pass --blender <path/to/blender.exe> or set BLENDER_EXE.'
        )
    cmd = [str(exe), '--background', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1', '--python', str(script), '--', *script_args]
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)


def inspect_file(input_path, role='accessory', blender_exe=None, report_out=None):
    src = Path(input_path).resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        rep = Path(report_out).resolve() if report_out else (Path(tmp) / 'report.json')
        res = run_blender(WORKER, ['report', '--input', str(src), '--report', str(rep), '--role', role], blender_exe)
        if res.returncode != 0 or not rep.is_file():
            raise RuntimeError(f'Blender report failed (exit {res.returncode}): {res.stderr[-600:] or res.stdout[-600:]}')
        return json.loads(rep.read_text(encoding='utf-8'))


def cleanup_file(input_path, output_path, role='accessory', target_tris=0, weld=1e-5, remove_degenerate=True,
                 blender_exe=None, report_out=None):
    src = Path(input_path).resolve(strict=True)
    dst = Path(output_path).resolve()
    if dst == src:
        raise ValueError('Refusing in-place overwrite: output path must differ from input path.')
    with tempfile.TemporaryDirectory() as tmp:
        rep = Path(report_out).resolve() if report_out else (Path(tmp) / 'report.json')
        args = [
            'cleanup', '--input', str(src), '--output', str(dst), '--report', str(rep),
            '--role', role, '--weld', str(weld), '--target-tris', str(target_tris),
        ]
        if remove_degenerate:
            args.append('--remove-degenerate')
        res = run_blender(WORKER, args, blender_exe)
        if rep.is_file():
            data = json.loads(rep.read_text(encoding='utf-8'))
            if res.returncode == 2 and data.get('status') == 'refused_unsafe_skinned':
                return data
        if res.returncode != 0 or not rep.is_file():
            raise RuntimeError(f'Blender cleanup failed (exit {res.returncode}): {res.stderr[-600:] or res.stdout[-600:]}')
        return json.loads(rep.read_text(encoding='utf-8'))


def generate_satchel(output_path, skinned=False, blender_exe=None):
    dst = Path(output_path).resolve()
    args = ['--output', str(dst)]
    if skinned:
        args.append('--skinned')
    res = run_blender(SYNTHETIC, args, blender_exe)
    if res.returncode != 0 or not dst.is_file():
        raise RuntimeError(f'Synthetic prop generation failed (exit {res.returncode}): {res.stderr[-600:] or res.stdout[-600:]}')
    return dst


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog='python -m tools.mesh_prep',
        description='Offline Blender mesh cleanup and triangle-budget reporting (Granstream Reforged).',
    )
    parser.add_argument('--blender', type=Path, default=None, help='Optional path to blender.exe.')
    sub = parser.add_subparsers(dest='command', required=True)

    p_rep = sub.add_parser('report', help='Inspect a mesh and report triangle budget and attribute integrity.')
    p_rep.add_argument('input', type=Path)
    p_rep.add_argument('--role', choices=('character', 'accessory'), default='accessory')
    p_rep.add_argument('--out', type=Path, default=None, help='Optional JSON report path.')

    p_cln = sub.add_parser('cleanup', help='Non-destructively clean and decimate an unskinned mesh into a new file.')
    p_cln.add_argument('input', type=Path)
    p_cln.add_argument('output', type=Path)
    p_cln.add_argument('--role', choices=('character', 'accessory'), default='accessory')
    p_cln.add_argument('--target-tris', type=int, default=3000, help='Target triangle count (0 = no decimation).')
    p_cln.add_argument('--weld', type=float, default=1e-5, help='Duplicate-vertex weld distance in meters.')
    p_cln.add_argument('--keep-degenerate', action='store_true', help='Skip degenerate face cleanup.')
    p_cln.add_argument('--out', type=Path, default=None, help='Optional JSON report path.')

    p_syn = sub.add_parser('make-satchel', help="Generate Lark's original synthetic copper courier satchel.")
    p_syn.add_argument('output', type=Path)
    p_syn.add_argument('--skinned', action='store_true', help='Attach test armature and vertex weights.')

    args = parser.parse_args(argv)
    if args.command == 'make-satchel':
        out = generate_satchel(args.output, skinned=args.skinned, blender_exe=args.blender)
        print(f'Generated synthetic copper courier satchel: {out}')
        return 0

    if args.command == 'report':
        rep = inspect_file(args.input, role=args.role, blender_exe=args.blender, report_out=args.out)
        b = rep['before']['budget']
        print(
            f"Report [{rep['source_name']}]: {b['triangles']} tris ({b['status']} for {b['role']}; "
            f"{b['pct_of_character_target']}% of 25k char target, {b['pct_of_character_max']}% of 40k max) | "
            f"skinned={rep['before']['any_skinned']}"
        )
        return 0

    if args.command == 'cleanup':
        rep = cleanup_file(
            args.input, args.output, role=args.role, target_tris=args.target_tris,
            weld=args.weld, remove_degenerate=not args.keep_degenerate,
            blender_exe=args.blender, report_out=args.out,
        )
        if rep['status'] == 'refused_unsafe_skinned':
            print('REFUSED: ' + '; '.join(r['detail'] for r in rep['refused_operations']))
            return 2
        b0 = rep['before']['budget']
        b1 = rep['after']['budget']
        print(
            f"Cleanup OK [{rep['source_name']} -> {rep['output_name']}]: "
            f"{b0['triangles']} -> {b1['triangles']} tris ({b1['status']} for {b1['role']}; "
            f"{b1['pct_of_character_target']}% of 25k char target) in {rep['elapsed_seconds']}s"
        )
        return 0

    return 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as err:
        sys.exit(f'Error: {err}')
