#!/usr/bin/env python3
"""Regenerate the two manually mapped GRL recipes (audio_policy_client, wifi_sdk).

Pure stdlib. Disassembly of every site was verified with capstone and by
tools/apply_guarded_elf_patch.py (which re-checks whole-file input_sha256, every `before`
byte range and whole-file output_sha256). See DONOR-ADAPT-GRL.md for the reasoning.

usage:
  python3 tools/donor-adapt/extra_manual_recipes.py <extracted-grl-system-root> <out-recipes-dir>
"""
import hashlib
import json
import struct
from pathlib import Path
import sys


def make(raw, path, specs, evidence):
    patched = bytearray(raw)
    changes = []
    for off, after in specs:
        b = raw[off:off + 4]
        patched[off:off + 4] = after
        changes.append({'offset': off, 'before': b.hex(), 'after': after.hex()})
    return {
        'name': Path(path).name,
        'path': path,
        'input_sha256': hashlib.sha256(raw).hexdigest(),
        'output_sha256': hashlib.sha256(patched).hexdigest(),
        'changes': changes,
        'relocation_evidence': evidence,
        'device_validated': False,
    }


def main():
    sys_root = Path(sys.argv[1]).resolve()
    out_dir = Path(sys.argv[2]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    ap_path = '/system/lib64/platformsdk/libaudio_policy_client.z.so'
    ap_raw = (sys_root / 'lib64' / 'platformsdk' / 'libaudio_policy_client.z.so').read_bytes()
    ap_rec = make(
        ap_raw, ap_path,
        [(0x35288, bytes.fromhex('01008052'))],  # mov w1, #0
        [{'kind': 'manual_grl_mapping', 'symbols': ['_ZN4OHOS13AudioStandard18AudioPolicyManager26GetAudioPolicyManagerProxyEb'],
          'note': 'GEM forced flag from and w0,w20,#1 to mov w0,#0. GRL flag `and w1,w20,#1` at file 0x35288 goes in w1 to helper 0x3543c: tbz w20,#0 selects vtable #0x20 (blocking LoadSystemAbility) when 1 vs vtable #0x28 (nonblocking GetSystemAbility, w1=#0xbc1 = SA 3009) when 0.'}])

    wf_path = '/system/lib64/platformsdk/libwifi_sdk.z.so'
    wf_raw = (sys_root / 'lib64' / 'platformsdk' / 'libwifi_sdk.z.so').read_bytes()
    ldr_after = struct.pack('<I', struct.unpack_from('<I', wf_raw, 0x48abc)[0] | 0x400)  # imm12 +1 -> vtable offset #0x20 -> #0x28
    wf_rec = make(
        wf_raw, wf_path,
        [(0x48abc, ldr_after), (0x48cc8, bytes.fromhex('1b000014'))],  # b +0x6c (same branch encoding as GEM)
        [
            {'kind': 'manual_grl_mapping', 'note': 'Site 1 (0x48abc): SystemAbilityManager vtable #0x20 (LoadSystemAbility blocking) -> #0x28 (nonblocking overload) in `ldr x9,[x23,#0x20]`.'},
            {'kind': 'manual_grl_mapping', 'note': 'Site 2 (0x48cc8): bl WifiSaLoadManager::GetInstance replaced by `b +0x6c` (1b000014) landing on instruction boundary 0x48d34 (adrp x8 starting failure log + mov w21,wzr return-false), skipping 27 instructions of blocking WifiSaLoadManager::LoadWifiSa and second LoadSystemAbility retry.'},
        ])

    for rec in (ap_rec, wf_rec):
        (out_dir / (rec['name'] + '.json')).write_text(json.dumps(rec, indent=2) + '\n', encoding='utf-8')
        print('wrote', rec['name'] + '.json')


if __name__ == '__main__':
    main()
