#!/usr/bin/env python3
"""Build every target in tools/build_current.py independently and record per-target results.

Unlike `build_current.py <targets...>` (one failing target aborts the run), this runs every
target's command separately so a missing optional header/library for one target does not hide
what the other targets produced. Writes work/full-build-report.json and prints a summary.

Exit code is 0 when the report was produced (CI artifact upload always runs); CI checks the
report summary separately if a threshold is wanted.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('build_current', ROOT / 'tools' / 'build_current.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

parser_args = sys.argv[1:]
out_dir = Path(os.environ.get('SHENG_FULL_OUT', str(ROOT / 'work' / 'current-build'))).resolve()
out_dir.mkdir(parents=True, exist_ok=True)

plan = mod.commands(out_dir)
selected = parser_args if parser_args else list(plan.keys())
report = {'total_targets': len(plan), 'selected': len(selected), 'passed': 0, 'failed': 0, 'results': {}}

for name in selected:
    if name not in plan:
        report['results'][name] = {'status': 'unknown-target'}
        report['failed'] += 1
        continue
    cmd = plan[name]
    t0 = time.time()
    try:
        p = subprocess.run([str(x) for x in cmd], cwd=str(ROOT), capture_output=True, text=True, timeout=180)
        rc = p.returncode
        out = (p.stdout or '') + (p.stderr or '')
    except subprocess.TimeoutExpired as e:
        rc = -1
        out = f'TIMEOUT: {e}'
    except Exception as e:
        rc = -2
        out = f'EXCEPTION: {e}'
    dt = round(time.time() - t0, 2)
    err_lines = [ln for ln in out.splitlines() if ('error:' in ln.lower() or 'cannot find' in ln.lower() or 'ld.lld' in ln)]
    status = 'ok' if rc == 0 else 'fail'
    report['results'][name] = {
        'status': status, 'returncode': rc, 'seconds': dt,
        'errors': err_lines[:15], 'tail': out.splitlines()[-12:],
    }
    if rc == 0:
        report['passed'] += 1
        print(f'PASS {name} ({dt}s)', flush=True)
    else:
        report['failed'] += 1
        print(f'FAIL {name} ({dt}s, rc={rc}): {err_lines[:2]}', flush=True)

report_path = ROOT / 'work' / 'full-build-report.json'
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(f"SUMMARY: {report['passed']}/{len(selected)} passed, {report['failed']} failed -> {report_path}", flush=True)

sys.exit(0 if report['failed'] == 0 else 1)
