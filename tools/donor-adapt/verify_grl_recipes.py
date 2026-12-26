#!/usr/bin/env python3
"""Verify every recipe in a GRL recipe directory with tools/apply_guarded_elf_patch.py.

usage:
  python tools/donor-adapt/verify_grl_recipes.py <extracted-grl-system-root> <recipes-dir> <work-out-dir>

<extracted-grl-system-root> is the directory containing the extracted EROFS system.img tree
(i.e. the directory that has `bin/init` and `lib64/...`, which fsck.erofs extracts to `<out>/system`).
Writes patched copies to <work-out-dir> and checks exit code 0 of apply_guarded_elf_patch.py for
each recipe (which enforces input_sha256, before-bytes and output_sha256). Exits 1 on any failure.
"""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools' / 'apply_guarded_elf_patch.py'


def main():
    sys_root = Path(sys.argv[1]).resolve()
    recipes_dir = Path(sys.argv[2]).resolve()
    out_dir = Path(sys.argv[3]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not (sys_root / 'bin' / 'init').is_file() or not (sys_root / 'lib64').is_dir():
        raise SystemExit(f'{sys_root} does not look like extracted system.img root (expected bin/init and lib64/)')

    ok = fail = 0
    for rf in sorted(recipes_dir.glob('*.json')):
        spec = json.loads(rf.read_text(encoding='utf-8'))
        name = spec.get('name') or Path(spec['path']).name
        src = None
        if name == 'init':
            cand = sys_root / 'bin' / 'init'
            if cand.is_file():
                src = cand
        else:
            lib64 = sys_root / 'lib64'
            direct = lib64 / name
            if direct.is_file():
                src = direct
            else:
                for sub in ('platformsdk', 'chipset-sdk-sp', 'chipset-sdk'):
                    cand = lib64 / sub / name
                    if cand.is_file():
                        src = cand
                        break
        if not src:
            print(f'FAIL {rf.name}: source file {name} not found under {sys_root}')
            fail += 1
            continue
        dst = out_dir / name
        if dst.exists():
            dst.unlink()
        r = subprocess.run([sys.executable, str(TOOL), '--manifest', str(rf),
                            '--input', str(src), '--output', str(dst)],
                           capture_output=True, text=True)
        if r.returncode == 0:
            ok += 1
            print(f'OK   {rf.name} -> {dst.name}')
        else:
            fail += 1
            print(f'FAIL {rf.name}: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else r.returncode}')
    print(f'SUMMARY: ok={ok} fail={fail}')
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
