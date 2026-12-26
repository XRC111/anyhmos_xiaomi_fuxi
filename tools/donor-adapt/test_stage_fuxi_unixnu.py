#!/usr/bin/env python3
"""Self-contained offline safety tests for tools/stage-fuxi-hmos-unixnu.py using a mock `adb`.

Uses only Python stdlib and temporary directories (never touches real devices or partitions).
Run: python3 tools/donor-adapt/test_stage_fuxi_unixnu.py
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
STAGER = HERE.parent / 'stage-fuxi-hmos-unixnu.py'

MOCK_SRC = r'''import hashlib, json, os, shutil, sys, base64
from pathlib import Path
fsdir = Path(os.environ['MOCK_FS_DIR'])
cfg = json.loads(Path(os.environ['MOCK_STATE']).read_text(encoding='utf-8'))
logs = fsdir / '_logs'; logs.mkdir(parents=True, exist_ok=True)
mnts_file = fsdir / '_mnts.json'
mnts = json.loads(mnts_file.read_text()) if mnts_file.exists() else {}
def save_mnts(): mnts_file.write_text(json.dumps(mnts))
def map_path(rp):
    rp = rp.rstrip('/')
    if rp == '/mnt/hmos-store' or rp.startswith('/mnt/hmos-store/'):
        return fsdir / 'mnt' / 'hmos-store' / rp[len('/mnt/hmos-store'):].lstrip('/')
    return fsdir / 'vfs' / rp.lstrip('/')
def sda33_path(): return fsdir / 'sda33.img'
def getprop(k): return str(cfg.get('props', {}).get(k, ''))
args = sys.argv[1:]
if args and args[0] == '-s': args = args[2:]
if args == ['devices']:
    print('List of devices attached\n%s\tdevice' % cfg.get('serial', 'a3130473')); sys.exit(0)
if args and args[0] == 'push':
    local, remote = Path(args[1]), args[2]
    dst = map_path(remote)
    if local.is_dir():
        if dst.exists(): shutil.rmtree(dst)
        shutil.copytree(local, dst)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local, dst)
        if cfg.get('corrupt_gfx') and dst.name == 'apply-grl-recipes.sh':
            dst.write_bytes(dst.read_bytes() + b'CORRUPTION')
    sys.exit(0)
if not args or args[0] != 'shell': sys.exit(2)
cmd_str = args[1]
if cmd_str.startswith('echo ') and '| su -c sh' in cmd_str:
    b64 = cmd_str.split()[1]
    script = base64.b64decode(b64).decode('utf-8')
    with open(logs / 'root_scripts.txt', 'a', encoding='utf-8') as f:
        f.write('--- BEGIN ---\n' + script + '\n--- END ---\n')
    if not cfg.get('root', True):
        print('su: permission denied', file=sys.stderr); sys.exit(1)
    commands = [l.strip() for l in script.splitlines() if l.strip() and not l.startswith('set -e')]
    out_lines = []; cwd = '/'; fail = False
    for raw in commands:
        clean_raw = raw.replace(' || true', '')
        segs = [x.strip().split('2>')[0].strip() for x in clean_raw.replace(' && ', ';').split(';') if x.strip()]
        for s in segs:
            rc = 0
            if s.startswith('sha256sum ') and '|' in s:
                p = map_path(s.split()[1])
                if p.is_file(): out_lines.append(hashlib.sha256(p.read_bytes()).hexdigest())
                else: rc = 1
            elif s == 'id': out_lines.append('uid=0(root) gid=0(root)')
            elif s.startswith('readlink -f /dev/block/by-name/unixnu'): out_lines.append(cfg.get('unixnu_target', '/dev/block/sda33'))
            elif s.startswith('blockdev --getsize64'): out_lines.append(str(cfg.get('unixnu_size', 34359738368)))
            elif s.startswith('cat /sys/class/block/sda33/uevent'):
                out_lines.append('MAJOR=259\nMINOR=17\nDEVNAME=sda33\nPARTNAME=' + cfg.get('partname', 'unixnu'))
            elif s.startswith('dd if=/dev/block/sda33'):
                data = sda33_path().read_bytes() if sda33_path().exists() else b'\x00' * 65536
                dcmd = s.split('|')[0]
                bs = int(dcmd.split('bs=')[1].split()[0]) if 'bs=' in dcmd else 512
                skip_b = int(dcmd.split('skip=')[1].split()[0]) * bs if 'skip=' in dcmd else 0
                cnt_b = int(dcmd.split('count=')[1].split()[0]) * bs if 'count=' in dcmd else len(data)
                h = data[skip_b:skip_b + cnt_b].hex()
                if "tr -d '[:space:]0'" in s: h = h.replace('0', '')
                out_lines.append(h)
            elif s.startswith('toybox blkid') or s.startswith('blkid'): pass
            elif s.startswith('mkdir -p '):
                for d in s[9:].split(): map_path(d).mkdir(parents=True, exist_ok=True)
            elif s.startswith('chmod '): pass
            elif s.startswith('rm -rf ') or s.startswith('rm -f '):
                p = map_path(s.split()[2])
                if p.is_dir(): shutil.rmtree(p)
                elif p.exists(): p.unlink()
            elif s.startswith('mv '):
                _, a, b = s.split(); shutil.move(str(map_path(a)), str(map_path(b)))
            elif s.startswith('touch '):
                p = map_path(s.split()[1]); p.parent.mkdir(parents=True, exist_ok=True); p.touch()
            elif s.startswith('ls '): out_lines.append('/system/bin/mkfs.ext4')
            elif 'mkfs.ext4' in s or 'mke2fs' in s:
                if '-F' in s:
                    with open(logs / 'mkfs_calls.txt', 'a') as f: f.write(s + '\n')
                    data = bytearray(sda33_path().read_bytes()) if sda33_path().exists() else bytearray(65536)
                    data[1080:1082] = b'\x53\xef'; sda33_path().write_bytes(bytes(data))
                else: out_lines.append('/system/bin/mkfs.ext4')
            elif s.startswith('mount -t ext4'):
                mnts[s.split()[-1]] = (s.split()[-2], 'ext4'); save_mnts()
            elif s.startswith('umount '):
                mnts.pop(s.split()[1], None); save_mnts()
            elif s.startswith('cat /proc/mounts'):
                for mp, (dev, fs) in mnts.items(): out_lines.append(f'{dev} {mp} {fs} rw,noatime 0 0')
            elif s.startswith('cd '):
                nc = s.split()[1]; cwd = nc if nc.startswith('/') else cwd.rstrip('/') + '/' + nc
            elif s.startswith('sha256sum -c '):
                mp = map_path(cwd.rstrip('/') + '/MANIFEST.sha256')
                if not mp.is_file(): rc = 1
                else:
                    for line in mp.read_text(encoding='utf-8').splitlines():
                        if not line.strip(): continue
                        sha, rel = line.split(None, 1); rel = rel.strip()
                        fp = map_path(cwd.rstrip('/') + '/' + rel)
                        actual = hashlib.sha256(fp.read_bytes()).hexdigest() if fp.is_file() else 'MISSING'
                        out_lines.append(f'{rel}: OK' if actual == sha else f'{rel}: FAILED')
                        if actual != sha: rc = 1
            elif s.startswith('find ') and 'chmod' in s: pass
            elif s in ('sync', 'exit 0'): pass
            else:
                if 'ls /system/bin/' in s: out_lines.append('/system/bin/mkfs.ext4')
            if rc != 0: fail = True
    print('\n'.join(out_lines)); sys.exit(1 if fail else 0)
if 'getprop' in cmd_str and cmd_str.startswith('for k in '):
    for k in cmd_str.split('for k in ')[1].split(';')[0].split(): print(getprop(k))
    sys.exit(0)
sys.exit(2)
'''


def main():
    with tempfile.TemporaryDirectory(prefix='stager-test-') as td:
        base = Path(td)
        mock_py = base / 'mock_adb.py'
        mock_py.write_text(MOCK_SRC, encoding='utf-8')

        donor = base / 'donor'
        donor.mkdir()
        for n in ('system.img', 'vendor.img', 'sys_prod.img'):
            (donor / n).write_bytes(n.encode() * 500 + b'\x01\x02\x03')

        # Small synthetic graphics.tar.gz with graphics/ root and consistent MANIFEST.sha256
        gfx_src = base / 'gfx' / 'graphics'
        gfx_src.mkdir(parents=True)
        (gfx_src / 'apply-grl-recipes.sh').write_bytes(b'#!/bin/sh\necho ok\n')
        (gfx_src / 'init-data-fuxi.sh').write_bytes(b'#!/bin/sh\necho data\n')
        sh_lines = []
        for name in ('apply-grl-recipes.sh', 'init-data-fuxi.sh'):
            sh_lines.append(f"{hashlib.sha256((gfx_src / name).read_bytes()).hexdigest()}  {name}")
        (gfx_src / 'MANIFEST.sha256').write_text('\n'.join(sh_lines) + '\n', encoding='utf-8', newline='\n')
        graphics_tar = base / 'graphics.tar.gz'
        with tarfile.open(graphics_tar, 'w:gz') as tf:
            for p in sorted(gfx_src.rglob('*')):
                tf.add(p, arcname=p.relative_to(gfx_src.parent).as_posix(), recursive=False)

        fuxi = {'serial': 'a3130473', 'props': {'ro.product.brand': 'Xiaomi', 'ro.product.device': 'fuxi',
                'ro.product.model': '2211133C', 'ro.boot.slot_suffix': '_a', 'sys.boot_completed': '1'}, 'root': True}
        huawei = {'serial': '47S5T20B17004496', 'props': {'ro.product.brand': 'HUAWEI', 'ro.product.device': 'HWLIO-L',
                  'ro.product.model': 'LIO-AN00m', 'ro.boot.slot_suffix': '_a', 'sys.boot_completed': '1'}}
        shng = b'SHNGROOT' + b'\x11' * (8192 - 8)

        def run_case(name, cfg, sda33_init=b'\x00' * 8192, extra_args=None, expect_ok=False, expect_mkfs=False, expect_zero_root=False):
            d = base / name
            d.mkdir()
            (d / 'sda33.img').write_bytes(sda33_init)
            cfg_file = d / 'cfg.json'
            cfg_file.write_text(json.dumps(cfg), encoding='utf-8')
            wrap = d / 'fake-adb.py'
            wrap.write_text(f"import os, subprocess, sys\nenv=dict(os.environ, MOCK_STATE={str(cfg_file)!r}, MOCK_FS_DIR={str(d)!r})\np=subprocess.run([sys.executable, {str(mock_py)!r}]+sys.argv[1:], env=env)\nsys.exit(p.returncode)\n", encoding='utf-8')
            if os.name == 'nt':
                bat = d / 'fake-adb.bat'
                bat.write_text(f'@python "{wrap}" %*\r\n', encoding='ascii')
                adb_path = str(bat)
            else:
                sh = d / 'fake-adb.sh'
                sh.write_text(f'#!/bin/sh\nexec python3 "{wrap}" "$@"\n', encoding='utf-8')
                sh.chmod(0o755)
                adb_path = str(sh)
            cmd = [sys.executable, str(STAGER), '--adb', adb_path, '--donor-dir', str(donor), '--graphics-tar', str(graphics_tar)] + (extra_args or [])
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            ok = r.returncode == 0
            sf = d / '_logs' / 'root_scripts.txt'
            scripts = sf.read_text(encoding='utf-8') if sf.exists() else ''
            mf = d / '_logs' / 'mkfs_calls.txt'
            mkfs = mf.read_text().strip() if mf.exists() else ''
            assert ok == expect_ok, f'{name}: expected ok={expect_ok}, got rc={r.returncode}\nstdout={r.stdout[-500:]}\nstderr={r.stderr[-500:]}'
            assert bool(mkfs) == expect_mkfs, f'{name}: mkfs mismatch {mkfs!r}'
            if expect_zero_root:
                assert not scripts, f'{name}: ran root commands on wrong device'
            return d, scripts

        run_case('01_huawei_blocked', huawei, expect_ok=False, expect_zero_root=True)
        run_case('02_nonroot_blocked', dict(fuxi, root=False), expect_ok=False)
        _, s3 = run_case('03_check_only_ios_data', fuxi, sda33_init=shng, expect_ok=True)
        for bad in ('mkfs', 'mount -t', 'umount', 'rm ', 'mv ', 'chmod', 'touch '):
            assert bad not in s3, f'read-only check executed {bad}'
        run_case('04_ios_data_no_format_refused', fuxi, sda33_init=shng, extra_args=['--apply'], expect_ok=False)
        d5, _ = run_case('05_format_and_stage', fuxi, sda33_init=shng, extra_args=['--apply', '--format'], expect_ok=True, expect_mkfs=True)
        for img in ('system.img', 'vendor.img', 'sys_prod.img'):
            assert (d5 / 'mnt' / 'hmos-store' / 'images' / img).read_bytes() == (donor / img).read_bytes()
        assert (d5 / 'mnt' / 'hmos-store' / 'graphics' / 'apply-grl-recipes.sh').is_file()
        assert not json.loads((d5 / '_mnts.json').read_text())

        ext4 = bytearray(b'KEEP_ME' + b'\x00' * 8185)
        ext4[1080:1082] = b'\x53\xef'
        run_case('06_ext4_no_reuse_refused', fuxi, sda33_init=bytes(ext4), extra_args=['--apply'], expect_ok=False)
        run_case('07_ext4_reuse_ok', fuxi, sda33_init=bytes(ext4), extra_args=['--apply', '--reuse-ext4'], expect_ok=True)
        run_case('08_wrong_size_refused', dict(fuxi, unixnu_size=1024), expect_ok=False)
        d9, _ = run_case('09_gfx_corruption_rejected', dict(fuxi, corrupt_gfx=True), extra_args=['--apply', '--format'], expect_ok=False, expect_mkfs=True)
        assert not json.loads((d9 / '_mnts.json').read_text())

        print('ALL 9 STAGER SAFETY TESTS PASSED')


if __name__ == '__main__':
    main()
