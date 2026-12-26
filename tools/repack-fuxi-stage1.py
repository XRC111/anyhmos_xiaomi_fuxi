#!/usr/bin/env python3
"""Build slot-B in-memory/partition test images for fuxi HarmonyOS Stage-1 bring-up.

Produces three files in --out (never writes to any device itself):
  boot.img         (v4, kernel & cmdline from --boot template, ramdisk empty like stock fuxi boot)
  init_boot.img    (v4, ramdisk from --init-boot with /init replaced by static fuxi init_entry,
                   and stock original /init preserved at /sheng-compat-v118/init.android.original)
  vendor_boot.img  (v4, vendor ramdisk from --vendor-boot with /sheng-compat-v118/* overlay merged,
                   all stock lib/modules/*.ko and dtb/bootconfig preserved)

Inputs:
  --boot, --init-boot, --vendor-boot   template images for the target kernel/dtb/cmdline
  --ramdisk-tar                        ramdisk.tar.gz from CI artifact fuxi-stage1-bundles

Requires: Python 3 + `lz4` (pip install lz4).
"""
import argparse
import hashlib
from pathlib import Path
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import android_boot_img as abi

PARTITION_LIMITS = {'boot': 201326592, 'init_boot': 8388608, 'vendor_boot': 100663296}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boot', type=Path, required=True)
    ap.add_argument('--init-boot', type=Path, required=True)
    ap.add_argument('--vendor-boot', type=Path, required=True)
    ap.add_argument('--ramdisk-tar', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='fuxi-rd-') as td:
        ram = Path(td)
        with tarfile.open(args.ramdisk_tar, 'r:gz') as tf:
            tf.extractall(ram, filter='data')
        rd_ib = ram / 'init_boot' / 'init'
        rd_vb = ram / 'vendor_boot'
        assert rd_ib.is_file() and (rd_vb / 'sheng-compat-v118' / 'hmos-probe').is_file()

        # 1. init_boot: swap /init with our static PID1 entry, put real stock /init in vendor overlay
        ib = abi.parse_boot_v4(args.init_boot)
        assert ib['kernel'] == b'' or len(ib['kernel']) < 1024, 'unexpected kernel inside init_boot'
        iraw, imethod = abi.decompress_ramdisk(ib['ramdisk'])
        icpio = abi.parse_cpio(iraw)
        stock_init_data = None
        found = False
        for e in icpio:
            if e['name'].lstrip('./') == 'init':
                stock_init_data = e['data']
                e['data'] = rd_ib.read_bytes()
                e['mode'] = 0o100750
                found = True
        assert found, 'stock /init entry not found inside init_boot ramdisk'
        ib['ramdisk'] = abi.compress_ramdisk(abi.build_cpio(icpio), imethod)
        abi.build_boot_v4(ib, out / 'init_boot.img')

        # 2. vendor_boot: merge vendor_boot overlay (with stock init.android.original injected) into platform fragment
        v = abi.parse_vendor_boot(args.vendor_boot)
        frag_blobs = []
        for i, e in enumerate(v['entries']):
            raw_frag = v['ramdisk_area'][e['rel_offset']:e['rel_offset'] + e['size']]
            if e['type'] == 1 or i == 0:
                frag_blobs.append(raw_frag)
            else:
                frag_blobs.append(raw_frag)

        # inject real stock /init into overlay dir copy inside temp dir
        (rd_vb / 'sheng-compat-v118' / 'init.android.original').write_bytes(stock_init_data)

        merged_first = None
        replaced_blobs = list(frag_blobs)
        for i, e in enumerate(v['entries']):
            blob = v['ramdisk_area'][e['rel_offset']:e['rel_offset'] + e['size']]
            raw, method = abi.decompress_ramdisk(blob)
            cpio = abi.parse_cpio(raw)
            if merged_first is None and (e['type'] == 1):
                merged, added, repl = abi.merge_cpio_entries(cpio, rd_vb)
                replaced_blobs[i] = abi.compress_ramdisk(abi.build_cpio(merged), method)
                merged_first = (added, repl, len(merged), method)
        assert merged_first is not None, 'no platform (type=1) fragment in vendor_boot'
        for i, e in enumerate(v['entries']):
            e['blob'] = replaced_blobs[i]
        abi.build_vendor_boot(v, out / 'vendor_boot.img')

        # 3. boot: keep template kernel & header fields; ramdisk empty like stock fuxi boot v4
        bt = abi.parse_boot_v4(args.boot)
        bt['ramdisk'] = b''
        abi.build_boot_v4(bt, out / 'boot.img')

    # Verify outputs by re-parsing and checking limits and hardlink completeness
    ib2 = abi.parse_boot_v4(out / 'init_boot.img')
    ir2, _ = abi.decompress_ramdisk(ib2['ramdisk'])
    ic2 = {e['name'].lstrip('./'): e['data'] for e in abi.parse_cpio(ir2)}
    with tarfile.open(args.ramdisk_tar, 'r:gz') as tf:
        f = tf.extractfile('init_boot/init')
        expected_init = f.read() if f else None
    assert ic2.get('init') == expected_init, 'init_boot /init does not match ramdisk.tar.gz static init'
    v2 = abi.parse_vendor_boot(out / 'vendor_boot.img')
    found_sc = None
    for e in v2['entries']:
        blob = v2['ramdisk_area'][e['rel_offset']:e['rel_offset'] + e['size']]
        raw, _ = abi.decompress_ramdisk(blob)
        m = {x['name']: x['data'] for x in abi.parse_cpio(raw)}
        if 'sheng-compat-v118/hmos-probe' in m:
            found_sc = m
    assert found_sc is not None
    required_hardlinks = [
        'busybox', 'drm-probe', 'hmos-ipc.ko', 'hmos-init-debug.cfg',
        'hmos-hdf-graphics.hcb', 'hmos-native-hilog', 'init.android.original',
        'hmos-probe',
    ]
    for name in required_hardlinks:
        assert f'sheng-compat-v118/{name}' in found_sc, f'missing ramdisk file required by init_entry hardlinks: {name}'
    assert found_sc['sheng-compat-v118/init.android.original'] == stock_init_data

    sizes = {}
    for k, name in [('boot', 'boot.img'), ('init_boot', 'init_boot.img'), ('vendor_boot', 'vendor_boot.img')]:
        p = out / name
        sz = p.stat().st_size
        assert sz <= PARTITION_LIMITS[k], f'{name} {sz} exceeds partition limit {PARTITION_LIMITS[k]}'
        sizes[name] = {'bytes': sz, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}

    import json
    (out / 'test-images-report.json').write_text(json.dumps({
        'images': sizes, 'merge': {'added': merged_first[0], 'replaced': merged_first[1], 'cpio_entries': merged_first[2], 'ramdisk_method': merged_first[3]},
        'note': 'Flash ONLY to inactive slot B (boot_b, vendor_boot_b, init_boot_b) after backing up current slot B images, or extract stock images first. Return to Android slot A with fastboot set_active a.',
    }, indent=2) + '\n', encoding='utf-8')
    print('Built test images OK:')
    for k, v in sizes.items():
        print(f"  {k:16s} {v['bytes']:>10} bytes  sha256={v['sha256']}")


if __name__ == '__main__':
    main()
