#!/usr/bin/env python3
"""Assemble the fuxi Stage-1 GRL runtime graphics bundle and ramdisk overlay.

Inputs:
  --recipe-inputs DIR   extracted grl-recipe-inputs.tar.gz (contains system/bin/init, system/lib64/...)
  --compat-build DIR    directory holding our 46 built compat binaries (from ohos-full-build artifact)
  --busybox FILE        static aarch64 busybox binary
  --ipc-ko FILE         sheng_hmos_ipc.ko (renamed hmos-ipc.ko in ramdisk)
  --out DIR             output directory for tarballs and stage1-build-report.json

What it produces inside <out>:
  graphics.tar.gz       graphics/ tree to unpack onto unixnu's /hmos-store/graphics:
                          donor-patched/         15 GRL-recipe-patched files (verified by apply_guarded_elf_patch.py)
                          compat-built/          our 46 compiled compat ELF binaries
                          apply-grl-recipes.sh   verifies sha256 of each patched file and bind-mounts it over its
                                                 /hmos-root target (init also placed at /compat/bin/init)
                          stage-compat-binaries.sh  verifies sha256 and stages our built libs/executables into /compat
                          start-native-desktop-v116.sh  non-blocking Stage-1 starter/log script
                          init-data-fuxi.sh      mounts unixnu data dir as HarmonyOS /data
  ramdisk.tar.gz        init_boot/init + vendor_boot/sheng-compat-v118/... overlay trees (for fastboot boot test images
                        assembled on the host from stock fuxi boot/vendor_boot/init_boot)
  stage1-build-report.json

Nothing here is flashable on its own and nothing touches a device; device_boot_tested is false.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PATCH_TOOL = ROOT / 'tools' / 'apply_guarded_elf_patch.py'
RUNTIME = ROOT / 'runtime'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--recipe-inputs', type=Path, required=True)
    ap.add_argument('--compat-build', type=Path, required=True)
    ap.add_argument('--busybox', type=Path, required=True)
    ap.add_argument('--ipc-ko', type=Path, required=True)
    ap.add_argument('--turnip-dir', type=Path, default=None,
                    help='optional directory (searched recursively) with libvulkan_freedreno.so and fuxi-turnip.json')
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()

    out = args.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    graphics = out / 'tree' / 'graphics'
    donor_patched_dir = graphics / 'donor-patched'
    compat_built_dir = graphics / 'compat-built'
    donor_patched_dir.mkdir(parents=True)
    compat_built_dir.mkdir(parents=True)

    recipes_dir = ROOT / 'patches' / 'donor' / 'grl-al10d-111'
    recipe_files = sorted(recipes_dir.glob('*.json'))
    assert len(recipe_files) >= 1

    patched_records = []
    for rf in recipe_files:
        spec = json.loads(rf.read_text(encoding='utf-8'))
        rel = spec['path'].lstrip('/')
        src = args.recipe_inputs.resolve() / rel
        assert src.is_file(), f'recipe input missing: {src}'
        tmp_out = out / '_tmp_patch' / spec['name']
        tmp_out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(PATCH_TOOL), '--manifest', str(rf),
                        '--input', str(src), '--output', str(tmp_out)], check=True, capture_output=True)
        dst = donor_patched_dir / spec['name']
        shutil.copyfile(tmp_out, dst)
        os.chmod(dst, 0o755 if spec['name'] == 'init' else 0o644)
        assert sha256(dst) == spec['output_sha256'], spec['name']
        patched_records.append({'name': spec['name'], 'path': spec['path'], 'sha256': spec['output_sha256'], 'bytes': dst.stat().st_size})
    shutil.rmtree(out / '_tmp_patch')

    # 46 compat binaries (search recursively so either zip root layout works)
    by_name = {}
    for p in sorted(args.compat_build.resolve().rglob('*')):
        if not p.is_file() or p.name in by_name:
            continue
        data = p.read_bytes()[:20]
        if len(data) >= 20 and data[:4] == b'\x7fELF':
            e_type = struct.unpack_from('<H', data, 16)[0]
            if e_type in (2, 3):  # ET_EXEC or ET_DYN only (never stage ET_REL .o objects)
                by_name[p.name] = p
    compat_records = []
    for name, p in sorted(by_name.items()):
        # The compat build's `init` is the init_boot entry stub (init_entry.c); /compat/bin/init
        # must be the patched HarmonyOS donor init staged by apply-grl-recipes.sh. Staging the
        # stub here would overwrite it and make PID 1 print SHENG_VENDOR_ENTRY_V118_FAILED.
        if name == 'init':
            continue
        dst = compat_built_dir / name
        shutil.copyfile(p, dst)
        is_shared = '.so' in name
        os.chmod(dst, 0o644 if is_shared else 0o755)
        compat_records.append({'name': name, 'sha256': sha256(dst), 'shared': is_shared})

    # Manifest sha256 entries are collected here and written at the very end so that all generated
    # shell scripts (*.sh) are also integrity-checked on device (not just donor-patched/ and compat-built/).

    # apply-grl-recipes.sh: binds patched donor libs over their /hmos-root targets; init to /compat/bin/init
    sh_lines = [
        '#!/bin/sh',
        '# Generated by tools/donor-adapt/build-grl-stage1.py from GRL recipes. Do not hand-edit.',
        'B=/busybox',
        'R=/hmos-root',
        'G=/graphics',
        'mkdir_ok() { $B mkdir -p "$1" || { echo "MKDIR_FAIL $1"; return 1; }; }',
        'bind_file() {',
        '  s="$1"; d="$2"',
        '  if [ ! -f "$d" ]; then echo "TARGET_MISSING $d"; return 1; fi',
        '  if $B mount --bind "$s" "$d" && $B mount -o remount,bind,ro "$d" 2>/dev/null; then',
        '    echo "BOUND $d"',
        '  else',
        '    echo "BIND_FAIL $d"',
        '    return 1',
        '  fi',
        '}',
        'fails=0',
    ]
    for rec in patched_records:
        name = rec['name']
        src = f'$G/donor-patched/{name}'
        sh_lines += [
            f'if echo "{rec["sha256"]}  {src}" | $B sha256sum -c - >/dev/null 2>&1; then',
        ]
        if name == 'init':
            sh_lines += [
                '  $B mkdir -p $R/compat/bin',
                f'  $B cp {src} $R/compat/bin/init.new && $B chmod 0755 $R/compat/bin/init.new && $B mv $R/compat/bin/init.new $R/compat/bin/init || fails=$((fails+1))',
            ]
        else:
            sh_lines += [
                f'  bind_file "{src}" "$R{rec["path"]}" || fails=$((fails+1))',
            ]
        sh_lines += [
            'else',
            f'  echo "PATCHED_SHA_MISMATCH {name}"; fails=$((fails+1))',
            'fi',
        ]
    sh_lines += [
        'echo "APPLY_GRL_RECIPES_DONE fails=$fails"',
        '# Exit 0 so stage-1 init handoff continues and we collect runtime logs.',
        'exit 0',
        '',
    ]
    (graphics / 'apply-grl-recipes.sh').write_text('\n'.join(sh_lines), encoding='utf-8', newline='\n')
    os.chmod(graphics / 'apply-grl-recipes.sh', 0o755)

    # stage-compat-binaries.sh: stages our 46 built ELF outputs into /hmos-root/compat
    cb_lines = [
        '#!/bin/sh',
        '# Generated: stage our built compat libraries and executables into /hmos-root/compat.',
        'B=/busybox',
        'R=/hmos-root',
        'G=/graphics',
        '$B mkdir -p $R/compat/lib64 $R/compat/bin',
        'staged=0; skipped=0',
    ]
    for rec in compat_records:
        name = rec['name']
        sub = 'lib64' if rec['shared'] else 'bin'
        mode = '0644' if rec['shared'] else '0755'
        src = f'$G/compat-built/{name}'
        dst = f'$R/compat/{sub}/{name}'
        cb_lines += [
            f'if echo "{rec["sha256"]}  {src}" | $B sha256sum -c - >/dev/null 2>&1; then',
            f'  $B cp {src} "{dst}.new" && $B chmod {mode} "{dst}.new" && $B mv "{dst}.new" "{dst}" && staged=$((staged+1)) || skipped=$((skipped+1))',
            'else',
            f'  echo "COMPAT_SHA_MISMATCH {name}"; skipped=$((skipped+1))',
            'fi',
        ]
    # Optional Turnip Vulkan driver (libvulkan_freedreno.so + ICD json) staged into /compat.
    turnip_files = []
    if args.turnip_dir:
        tdir = args.turnip_dir.resolve()
        tso = next(tdir.rglob('libvulkan_freedreno.so'), None)
        tjson = next(tdir.rglob('fuxi-turnip.json'), None)
        if tso is not None and tjson is not None:
            tdst = graphics / 'turnip'
            tdst.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(tso, tdst / 'libvulkan_freedreno.so')
            shutil.copyfile(tjson, tdst / 'fuxi-turnip.json')
            os.chmod(tdst / 'libvulkan_freedreno.so', 0o644)
            os.chmod(tdst / 'fuxi-turnip.json', 0o644)
            turnip_files.append(('turnip/libvulkan_freedreno.so', 'compat/lib64/libvulkan_freedreno.so', '0644'))
            turnip_files.append(('turnip/fuxi-turnip.json', 'compat/etc/vulkan/icd.d/fuxi-turnip.json', '0644'))
            print('Turnip Vulkan driver staged into graphics/turnip/')
        else:
            print('WARNING: --turnip-dir given but libvulkan_freedreno.so / fuxi-turnip.json not both found')

    if turnip_files:
        cb_lines.append('$B mkdir -p $R/compat/etc/vulkan/icd.d')
        for rel_src, rel_dst, mode in turnip_files:
            src = f'$G/{rel_src}'
            dst = f'$R/{rel_dst}'
            cb_lines += [
                f'if echo "{sha256(graphics / rel_src)}  {src}" | $B sha256sum -c - >/dev/null 2>&1; then',
                f'  $B cp {src} "{dst}.new" && $B chmod {mode} "{dst}.new" && $B mv "{dst}.new" "{dst}" && echo "TURNIP_STAGED {dst}" || echo "TURNIP_STAGE_FAIL {dst}"',
                f'else echo "TURNIP_SHA_MISMATCH {src}"; fi',
            ]
    cb_lines += [
        'echo "STAGE_COMPAT_BINARIES_DONE staged=$staged skipped=$skipped"',
        'exit 0',
        '',
    ]
    (graphics / 'stage-compat-binaries.sh').write_text('\n'.join(cb_lines), encoding='utf-8', newline='\n')
    os.chmod(graphics / 'stage-compat-binaries.sh', 0o755)

    starter = '''#!/bin/sh
# Stage-1 non-blocking starter: logs a marker + mount snapshot into /dev/kmsg and returns.
# Runs inside the fork child started by fuxi-hmos-probe (kind=2 autostart).
echo "FUXI_STAGE1_STARTER begin" > /dev/kmsg 2>/dev/null || true
sleep 5
echo "FUXI_STAGE1_STARTER mounts:" > /dev/kmsg 2>/dev/null || true
/busybox head -n 40 /proc/mounts > /dev/kmsg 2>/dev/null || true
exit 0
'''
    (graphics / 'start-native-desktop-v116.sh').write_text(starter, encoding='utf-8', newline='\n')
    os.chmod(graphics / 'start-native-desktop-v116.sh', 0o755)

    shutil.copyfile(RUNTIME / 'compat' / 'graphics' / 'init-data-fuxi.sh', graphics / 'init-data-fuxi.sh')
    os.chmod(graphics / 'init-data-fuxi.sh', 0o755)

    # Optional extra script run by fuxi_stage_runtime() in the outer namespace (stdout/stderr captured
    # by graphics_run_script). Background children must not inherit pipes, so redirect all fds to files.
    extra = '''#!/bin/sh
# Optional Stage-1 extras (runs in outer namespace before chroot). Safe to edit on unixnu.
B=/busybox
$B mkdir -p /hmos-root/data/local/tmp
if [ -x /hmos-root/compat/bin/fuxi-evdev-bridge ]; then
  (
    $B setsid /hmos-root/compat/bin/fuxi-evdev-bridge </dev/null >/hmos-root/data/local/tmp/fuxi-evdev.log 2>&1 &
  )
  echo "FUXI_EXTRA_TOUCH_STARTED"
fi
if [ -x /hmos-root/compat/bin/fuxi-turnip-probe ] && [ -f /hmos-root/compat/lib64/libvulkan_freedreno.so ]; then
  (
    $B setsid /hmos-root/compat/bin/fuxi-turnip-probe /hmos-root/compat/lib64/libvulkan_freedreno.so </dev/null >/hmos-root/data/local/tmp/fuxi-turnip-probe.log 2>&1 &
  )
  echo "FUXI_EXTRA_TURNIP_PROBE_STARTED"
fi
exit 0
'''
    (graphics / 'fuxi-extra.sh').write_text(extra, encoding='utf-8', newline='\n')
    os.chmod(graphics / 'fuxi-extra.sh', 0o755)

    manifest_lines = []
    for rec in patched_records:
        manifest_lines.append(f"{rec['sha256']}  donor-patched/{rec['name']}")
    for rec in compat_records:
        manifest_lines.append(f"{rec['sha256']}  compat-built/{rec['name']}")
    for rel_src, _rel_dst, _mode in turnip_files:
        manifest_lines.append(f"{sha256(graphics / rel_src)}  {rel_src}")
    for shf in sorted(graphics.glob('*.sh')):
        manifest_lines.append(f"{sha256(shf)}  {shf.name}")
    (graphics / 'MANIFEST.sha256').write_text('\n'.join(manifest_lines) + '\n', encoding='utf-8', newline='\n')

    # ramdisk trees for host-side injection into stock fuxi boot/vendor_boot/init_boot
    ram = out / 'ramdisk-tree'
    (ram / 'init_boot').mkdir(parents=True)
    (ram / 'vendor_boot' / 'sheng-compat-v118').mkdir(parents=True)
    sc = ram / 'vendor_boot' / 'sheng-compat-v118'

    def copy_exec(src, dst):
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o755)

    # init_boot /init = our static init_entry binary
    init_bin = by_name.get('init')
    assert init_bin and init_bin.is_file(), 'missing built static init in compat-build'
    copy_exec(init_bin, ram / 'init_boot' / 'init')

    copy_exec(compat_built_dir / 'fuxi-hmos-probe', sc / 'hmos-probe')
    copy_exec(args.busybox.resolve(), sc / 'busybox')
    vb = by_name.get('vblank_probe')
    assert vb is not None, 'missing vblank_probe in compat-build'
    copy_exec(vb, sc / 'drm-probe')
    shutil.copyfile(args.ipc_ko.resolve(), sc / 'hmos-ipc.ko')
    os.chmod(sc / 'hmos-ipc.ko', 0o644)
    shutil.copyfile(RUNTIME / 'compat' / 'hmos-init-debug.cfg', sc / 'hmos-init-debug.cfg')
    os.chmod(sc / 'hmos-init-debug.cfg', 0o644)
    # placeholder hcb: required by init_entry hardlink list, unused because fuxi loop runtime skips graphics_ram_root()
    (sc / 'hmos-hdf-graphics.hcb').write_bytes(b'\0\0\0\0')
    os.chmod(sc / 'hmos-hdf-graphics.hcb', 0o644)
    # init_entry.c hardlinks 9 entries from /sheng-compat-v118/ into / and fails closed unless all 9 exist.
    # hmos-native-hilog is checked only via access() (flag file); init.android.original is the fallback
    # stock Android init (replaced with real stock /init from init_boot.img by repack-fuxi-stage1.py on host).
    (sc / 'hmos-native-hilog').write_bytes(b'')
    os.chmod(sc / 'hmos-native-hilog', 0o644)
    (sc / 'init.android.original').write_text('#!/busybox sh\nexit 0\n', encoding='utf-8')
    os.chmod(sc / 'init.android.original', 0o755)

    report = {
        'device_boot_tested': False,
        'recipes_applied': len(patched_records),
        'recipes_verified_with_apply_guarded_elf_patch': True,
        'patched': patched_records,
        'compat_binaries': len(compat_records),
        'turnip_included': bool(turnip_files),
        'unresolved_recipes_not_patched': [
            'system/lib64/libdevicestatus_service.z.so',
            'system/lib64/libmemmgrservice.z.so',
        ],
        'note': 'Place contents of graphics.tar.gz (graphics/ dir) onto ext4 partition unixnu as /hmos-store/graphics, donor EROFS images as /hmos-store/images/{system,vendor,sys_prod}.img. ramdisk-tree/init_boot/init replaces /init in init_boot ramdisk; ramdisk-tree/vendor_boot/* overlays vendor_boot ramdisk. Use fastboot boot in-memory only.',
    }
    (out / 'stage1-build-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')

    for tarname, base, arc_root in [
        ('graphics.tar.gz', out / 'tree', '.'),
        ('ramdisk.tar.gz', ram, '.'),
    ]:
        tarpath = out / tarname
        with tarfile.open(tarpath, 'w:gz') as tf:
            for p in sorted(base.rglob('*')):
                arcname = p.relative_to(base).as_posix()
                tf.add(p, arcname=arcname, recursive=False)
        print(f'wrote {tarpath} ({tarpath.stat().st_size} bytes, sha256 {sha256(tarpath)})')


if __name__ == '__main__':
    main()
