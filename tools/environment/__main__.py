"""CLI for Granstream Reforged offline environment texture inventory and 2x local staging."""
import argparse
import json
from pathlib import Path
import sys

from .inventory import build_inventory
from .staging import rollback_staging, stage_environment


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog='python -m tools.environment',
        description='Offline environment texture inventory and 2x local staging (Granstream Reforged).',
    )
    sub = parser.add_subparsers(dest='command', required=True)

    p_inv = sub.add_parser('inventory', help='Run an offline dry-run texture inventory.')
    p_inv.add_argument('source', type=Path, help='User-provided source texture dump directory.')
    p_inv.add_argument('--out', type=Path, default=None, help='Optional JSON output path.')

    p_stage = sub.add_parser('stage', help='Prepare 2x environment enhancements in a separate staging directory.')
    p_stage.add_argument('source', type=Path, help='User-provided source texture dump directory.')
    p_stage.add_argument('staging', type=Path, help='Separate staging directory (must not overlap source).')
    p_stage.add_argument('--strength', type=int, default=65, help='Enhancement blend strength 0-100 (default: 65).')
    p_stage.add_argument('--dry-run', action='store_true', help='Plan enhancements without writing files.')
    p_stage.add_argument('--force', action='store_true', help='Rebuild all environment textures ignoring cache.')
    p_stage.add_argument('--no-prune', action='store_true', help='Do not remove stale staged outputs.')

    p_rb = sub.add_parser('rollback', help='Remove manifest-tracked staged environment textures.')
    p_rb.add_argument('staging', type=Path, help='Staging directory to roll back.')

    args = parser.parse_args(argv)
    if args.command == 'inventory':
        report = build_inventory(args.source)
        text = json.dumps(report, indent=2, sort_keys=True)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text + '\n', encoding='utf-8')
            print(f"Wrote inventory to {args.out}")
        s = report['summary']
        print(
            f"Inventory complete: {s['valid']} valid, {s['malformed']} malformed, {s['skipped']} skipped, "
            f"{s['duplicate_groups']} duplicate group(s) | actions={s['actions']} | categories={s['categories']}"
        )
        return 0

    if args.command == 'stage':
        manifest = stage_environment(
            args.source,
            args.staging,
            strength=args.strength,
            dry_run=args.dry_run,
            force=args.force,
            prune=not args.no_prune,
        )
        st = manifest['stats']
        mode = 'Dry-run' if st['dry_run'] else 'Staging'
        print(
            f"{mode} complete: enhanced={st['enhanced']}, cached={st['cached']}, "
            f"kept_unchanged={st['kept_unchanged']}, kept_unmanaged={st['kept_unmanaged']}, "
            f"pruned={st['pruned']}, failed={st['failed']}"
        )
        return 0

    if args.command == 'rollback':
        res = rollback_staging(args.staging)
        print(
            f"Rollback complete: removed={res['removed']}, kept_unmanaged={res['kept_unmanaged']}, "
            f"manifest_removed={res['manifest_removed']}"
        )
        return 0

    return 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(f'Error: {error}')
