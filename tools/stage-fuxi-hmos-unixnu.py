#!/usr/bin/env python3
"""Stage HarmonyOS Stage-1 files onto fuxi's 32 GiB `unixnu` partition (sda33).

Safety model:
  - Hard-refuses any device whose brand is not Xiaomi/fuxi, or device != fuxi / model != 2211133C
    (explicitly protects unrelated phones such as a Huawei connected on USB).
  - Requires root via `su -c sh` (uid=0), Android slot _a and sys.boot_completed=1.
  - Refuses any partition other than `/dev/block/sda33` (by-name symlink, PARTNAME=unixnu uevent,
    and size 34359738368 bytes all checked).
  - `--check` (default) is strictly read-only: inspects filesystem signature of sda33
    (ext4 / iOS SHNGROOT / zeroed / other) and never formats, mounts, chmods or deletes.
  - `--apply` requires either `--reuse-ext4` (keep existing ext4) or explicit `--format`
    (mkfs.ext4 on sda33 only) — never formats silently.
  - Every pushed donor image is verified by full sha256sum on the device; graphics files are
    verified against MANIFEST.sha256 from the bundle before atomically swapping into place.
    Unmounts cleanly at the end.

Only touches `unixnu` (sda33). Never mounts, formats, or writes Android `super` or `userdata`.
Root commands are base64-encoded into a script piped into `su -c sh` with `set -e`, so script
text with spaces/pipes/quotes is never mis-parsed through adb's argument concatenation.
"""
import argparse
import base64
import hashlib
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

UNIXNU_BYTES = 34_359_738_368


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


class Device:
    def __init__(self, adb, serial=None):
        self.adb = adb
        self.serial = serial

    def _base(self):
        cmd = [self.adb]
        if self.serial:
            cmd += ['-s', self.serial]
        return cmd

    def run(self, args, check=True):
        p = subprocess.run(self._base() + list(args), capture_output=True, text=True, timeout=1800)
        if check and p.returncode != 0:
            raise RuntimeError(f'adb {args[:3]} failed rc={p.returncode}: {p.stderr[-500:]}\n{p.stdout[-500:]}')
        return p.stdout.strip()

    def sh(self, script, check=True, check_e=True):
        body = ('set -e\n' if check_e else '') + script + '\n'
        b64 = base64.b64encode(body.encode('utf-8')).decode('ascii')
        # Single shell argument to `adb shell` so adb's server does not split unquoted words.
        return self.run(['shell', f'echo {b64} | base64 -d | su -c sh'], check=check)

    def sh_nonroot(self, script, check=True):
        # single string after `shell`
        return self.run(['shell', script], check=check)

    def push(self, local, remote):
        self.run(['push', str(local), remote])

    def props(self, keys):
        script = 'for k in ' + ' '.join(keys) + '; do echo "$(getprop $k)"; done'
        out = self.sh_nonroot(script)
        vals = out.splitlines()
        return {k: (vals[i].strip() if i < len(vals) else '') for i, k in enumerate(keys)}


def guard_device(d):
    out = subprocess.run([d.adb, 'devices'], capture_output=True, text=True, check=True, timeout=30).stdout
    lines = [l.split() for l in out.splitlines()[1:] if l.strip()]
    online = [parts[0] for parts in lines if len(parts) >= 2 and parts[1] == 'device']
    if not online:
        raise SystemExit('No device in `adb devices` state "device". Connect fuxi on Android slot A with USB debugging.')
    if d.serial is None:
        if len(online) != 1:
            raise SystemExit(f'Multiple devices online {online}; pass --serial explicitly.')
        d.serial = online[0]
    if d.serial not in online:
        raise SystemExit(f'Selected serial {d.serial} is not in device state (online={online}).')

    p = d.props(['ro.product.brand', 'ro.product.device', 'ro.product.model', 'ro.boot.slot_suffix', 'sys.boot_completed'])
    print('Device props:', p)
    if p['ro.product.brand'].upper() == 'HUAWEI':
        raise SystemExit('REFUSED: connected device brand is HUAWEI. This stager is ONLY for Xiaomi fuxi.')
    if p['ro.product.device'] != 'fuxi' or p['ro.product.model'] != '2211133C':
        raise SystemExit(f"REFUSED: not fuxi/2211133C (device={p['ro.product.device']} model={p['ro.product.model']})")
    if p['ro.boot.slot_suffix'] != '_a' or p['sys.boot_completed'] != '1':
        raise SystemExit(f"REFUSED: must be booted Android on slot _a (slot={p['ro.boot.slot_suffix']} boot_completed={p['sys.boot_completed']})")

    id_out = d.sh('id', check=False, check_e=False)
    if 'uid=0' not in id_out:
        raise SystemExit(f'REFUSED: root `su -c sh` (id) did not return uid=0 (got: {id_out!r}). Need KernelSU/root su.')
    print('Root OK:', id_out)


def guard_partition(d):
    link = d.sh('readlink -f /dev/block/by-name/unixnu').strip()
    size_str = d.sh('blockdev --getsize64 /dev/block/by-name/unixnu').strip()
    uevent = d.sh('cat /sys/class/block/sda33/uevent')
    size = int(size_str)
    print(f'unixnu -> {link}, size={size}, uevent PARTNAME={[l for l in uevent.splitlines() if "PARTNAME" in l]}')
    if link != '/dev/block/sda33':
        raise SystemExit(f'REFUSED: /dev/block/by-name/unixnu resolves to {link}, expected /dev/block/sda33')
    if size != UNIXNU_BYTES:
        raise SystemExit(f'REFUSED: unixnu size {size} != {UNIXNU_BYTES}')
    if 'PARTNAME=unixnu' not in uevent.splitlines():
        raise SystemExit('REFUSED: /sys/class/block/sda33/uevent does not report PARTNAME=unixnu')


def inspect_fs(d):
    # ext4 superblock magic 0x53EF at byte offset 1080; use POSIX [:space:] (no backslash escapes)
    sig_hex = d.sh("dd if=/dev/block/sda33 bs=1 skip=1080 count=2 2>/dev/null | od -An -tx1 | tr -d '[:space:]'").strip()
    head8_hex = d.sh("dd if=/dev/block/sda33 bs=8 count=1 2>/dev/null | od -An -tx1 | tr -d '[:space:]'").strip()
    shn_hex = b'SHNGROOT'.hex()
    if sig_hex == '53ef':
        kind = 'ext4'
    elif head8_hex == shn_hex:
        kind = 'ios-shngroot'
    else:
        nz = d.sh("dd if=/dev/block/sda33 bs=4096 count=1 2>/dev/null | od -An -v -tx1 | tr -d '[:space:]0'").strip()
        kind = 'zeroed-or-empty' if nz == '' else f'unknown data (ext4magic={sig_hex!r} head8={head8_hex!r})'
    label = d.sh('toybox blkid /dev/block/sda33 2>/dev/null || true', check=False, check_e=False)
    print(f'Current unixnu(sda33) content: kind={kind} blkid={label!r}')
    return kind


def apply_stage(d, donor_dir, graphics_tar, gpu_fw_dir, do_format, reuse_ext4):
    kind = inspect_fs(d)
    has_ext4 = kind == 'ext4'
    if not has_ext4 and not do_format:
        raise SystemExit(f'unixnu is currently {kind} (not ext4). Re-run with --apply --format to format sda33 ext4 (explicit confirmation required).')
    if has_ext4 and not do_format and not reuse_ext4:
        raise SystemExit('unixnu already has an ext4 filesystem. Pass --reuse-ext4 to keep it (update images/graphics) or --format to reformat.')

    mnt = '/mnt/hmos-store'
    d.sh(f'mkdir -p {mnt}')
    if not has_ext4 or do_format:
        mkfs = d.sh('ls /system/bin/mkfs.ext4 2>/dev/null || ls /system/bin/mke2fs 2>/dev/null || true').strip()
        if not mkfs:
            raise SystemExit('mkfs.ext4 not found on device (/system/bin/mkfs.ext4)')
        print(f'Formatting unixnu (sda33) with {mkfs} ...')
        d.sh(f'{mkfs} -F -b 4096 -L hmos-store /dev/block/sda33')

    mnts = d.sh('cat /proc/mounts')
    for line in mnts.splitlines():
        if line.startswith('/dev/block/sda33 ') and not line.startswith(f'/dev/block/sda33 {mnt} '):
            mp = line.split()[1]
            d.sh(f'umount {mp}')

    d.sh(f'mount -t ext4 -o rw,noatime /dev/block/sda33 {mnt} 2>/dev/null || true')
    mnts = d.sh('cat /proc/mounts')
    if not any(l.startswith(f'/dev/block/sda33 {mnt} ext4 ') for l in mnts.splitlines()):
        raise RuntimeError(f'Failed to mount sda33 ext4 at {mnt}. Check filesystem (fsck) before retrying.')

    try:
        d.sh(f'chmod 0777 {mnt} && mkdir -p {mnt}/images {mnt}/stock-gpu-firmware && chmod 0777 {mnt}/images')

        for name in ('system.img', 'vendor.img', 'sys_prod.img'):
            src = Path(donor_dir) / name
            if not src.is_file():
                raise SystemExit(f'Local donor image missing: {src}')
            local_sha = sha256_file(src)
            dst = f'{mnt}/images/{name}'
            print(f'Pushing {name} ({src.stat().st_size / 1e9:.3f} GB) ...')
            d.push(src, dst)
            dev_sha = d.sh(f'sha256sum {dst} | cut -d" " -f1').strip()
            print(f'  device sha256={dev_sha} match={dev_sha == local_sha}')
            if dev_sha != local_sha:
                d.sh(f'rm -f {dst}')
                raise SystemExit(f'ABORT: sha256 mismatch on {name} ({dev_sha} != {local_sha}); deleted incomplete file.')

        with tempfile.TemporaryDirectory(prefix='grl-gfx-') as td:
            gdir = Path(td) / 'gfx'
            gdir.mkdir()
            with tarfile.open(graphics_tar, 'r:gz') as tf:
                tf.extractall(gdir, filter='data')
            # graphics.tar.gz from build-grl-stage1.py has top-level 'graphics/'; accept root layout too.
            gfx_root = gdir / 'graphics' if (gdir / 'graphics' / 'apply-grl-recipes.sh').is_file() else gdir
            if not (gfx_root / 'apply-grl-recipes.sh').is_file() or not (gfx_root / 'MANIFEST.sha256').is_file():
                raise SystemExit('graphics.tar.gz missing apply-grl-recipes.sh or MANIFEST.sha256 at root')
            # Verify CRLF-free scripts before pushing
            for shf in gfx_root.glob('*.sh'):
                if b'\r\n' in shf.read_bytes():
                    raise SystemExit(f'Script {shf.name} has CRLF line endings; refusing to push broken shell script')

            d.sh(f'rm -rf {mnt}/graphics.staging && mkdir -p {mnt}/graphics.staging')
            for item in sorted(gfx_root.iterdir()):
                print(f'Pushing graphics/{item.name} ...')
                d.push(item, f'{mnt}/graphics.staging/{item.name}')
            d.sh(f'chmod -R a+rX {mnt}/graphics.staging && find {mnt}/graphics.staging -name "*.sh" -exec chmod 0755 {{}} +')
            check_out = d.sh(f'cd {mnt}/graphics.staging && sha256sum -c MANIFEST.sha256', check=False, check_e=False)
            lines = [l for l in check_out.splitlines() if l.strip()]
            bad = [l for l in lines if not l.endswith(': OK')]
            if bad or len(lines) < 1:
                raise SystemExit(f'graphics MANIFEST.sha256 verification failed on device: {bad[:10] or check_out[:300]}')
            print(f'graphics MANIFEST.sha256 verified OK on device ({len(lines)} entries).')
            d.sh(f'rm -rf {mnt}/graphics.old; if test -e {mnt}/graphics; then mv {mnt}/graphics {mnt}/graphics.old; fi; mv {mnt}/graphics.staging {mnt}/graphics; rm -rf {mnt}/graphics.old')

        if gpu_fw_dir:
            gfw = Path(gpu_fw_dir)
            if not gfw.is_dir():
                raise SystemExit(f'--gpu-fw-dir not a directory: {gfw}')
            for item in sorted(gfw.iterdir()):
                if item.is_file():
                    d.push(item, f'{mnt}/stock-gpu-firmware/{item.name}')
            print('Pushed GPU firmware files to stock-gpu-firmware/.')
        d.sh(f'mkdir -p {mnt}/data && chmod 0755 {mnt} {mnt}/images {mnt}/graphics')
        print('STAGE_APPLY_COMPLETE')
    finally:
        d.sh('sync; umount ' + mnt, check=False, check_e=False)
        mnts_after = d.sh('cat /proc/mounts')
        if '/dev/block/sda33 ' in mnts_after:
            print('WARNING: sda33 still listed in /proc/mounts after umount attempt!')
        else:
            print('unixnu(sda33) cleanly unmounted.')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--adb', default=r'D:\code\fuxi-out\pt\platform-tools\adb.exe')
    ap.add_argument('--serial')
    ap.add_argument('--donor-dir', type=Path, default=Path(r'D:\code\_anyhmos\hmos7\donor'))
    ap.add_argument('--graphics-tar', type=Path)
    ap.add_argument('--gpu-fw-dir', type=Path,
                    default=Path(r'D:\code\fuxi-out\collect\fuxi-collect\firmware') if Path(r'D:\code\fuxi-out\collect\fuxi-collect\firmware').is_dir() else None,
                    help='local directory of GPU firmware files (defaults to fuxi-collect firmware dir if present)')
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--format', action='store_true', help='format sda33 as ext4 (destroys whatever is currently on unixnu)')
    ap.add_argument('--reuse-ext4', action='store_true', help='keep existing ext4 on unixnu and update images/graphics')
    args = ap.parse_args()

    d = Device(args.adb, args.serial)
    guard_device(d)
    guard_partition(d)
    inspect_fs(d)
    if not args.apply:
        print('CHECK ONLY (read-only). Pass --apply with --format (if needed) or --reuse-ext4 and --graphics-tar to stage.')
        return
    if not args.graphics_tar or not Path(args.graphics_tar).is_file():
        raise SystemExit('--apply requires --graphics-tar <path to graphics.tar.gz from fuxi-stage1-bundles>')
    apply_stage(d, args.donor_dir, args.graphics_tar, args.gpu_fw_dir, args.format, args.reuse_ext4)


if __name__ == '__main__':
    main()
