"""Re-anchor the GEM-W00 207.0.0.111(SP12) donor-Library recipes onto the GRL-AL10D 7.0.0.111 donor.

The sheng compat layer does not patch by address: every recipe carries the whole-file SHA-256 of its
input and the exact bytes before/after each change. A different donor build has the same libraries at
other offsets, so the recipe has to be re-derived for this unit's donor.

For each change this script looks for the recipe's `before` bytes in the GRL library. When the recipe
names an anchor symbol (cGS-style relocation_evidence: normalized_aarch64_context with symbols), the
search is restricted to that symbol's [value, value+size) range in the ELF. A node with exactly one
hit is accepted; zero or several hits are left unresolved and reported.

    python adapt-donor-recipes.py <gem-recipes-dir> <extracted-grl-tree> <out-dir>

The extracted GRL tree is the fsck.erofs extraction of system.img (root contains system/ and vendor/).
Only writes JSON recipes and a report; never modifies the donor images.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile

GEM = Path(sys.argv[1])
TREE = Path(sys.argv[2])
OUT = Path(sys.argv[3])


def locate(name):
    r = TREE / ('bin/' + name if name == 'init' else 'lib64/' + name)
    if r.is_file():
        return r
    for p in ('lib64/platformsdk/' + name, 'lib64/' + name):
        if (TREE / p).is_file():
            return TREE / p
    return None


def sym_ranges(path, names):
    """[start, end) file offsets of each named symbol in .dynsym/.symtab."""
    fh = open(path, 'rb')
    elf = ELFFile(fh)
    segs = [(s['p_vaddr'], s['p_offset'], s['p_filesz']) for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
    out = []
    for secname in ('.dynsym', '.symtab'):
        sec = elf.get_section_by_name(secname)
        if not sec:
            continue
        for s in sec.iter_symbols():
            if s.name in names and s['st_size']:
                v, sz = s['st_value'], s['st_size']
                for va, off, filesz in segs:
                    if va <= v < va + filesz:
                        out.append((off + v - va, off + v - va + sz))
    return out


result = {}
summary = []
for rf in sorted(GEM.glob('*.json')):
    rec = json.loads(rf.read_text(encoding='utf-8'))
    path = rec.get('path')
    if not path:
        summary.append((rf.name, 'skipped: no path field'))
        continue
    name = Path(path).name
    lp = locate(name)
    if not lp:
        summary.append((rf.name, 'UNRESOLVED: file not in GRL extraction'))
        continue
    data = bytearray(lp.read_bytes())
    all_ranges = []
    for ev in rec.get('relocation_evidence', []):
        if ev.get('kind') == 'normalized_aarch64_context' and ev.get('symbols'):
            all_ranges += sym_ranges(lp, set(ev['symbols']))
    changes = []
    ok = True
    evs = rec.get('changes') and rec.get('relocation_evidence', [])
    per_change = len(evs) == len(rec['changes'])
    for ci, ch in enumerate(rec['changes']):
        before = bytes.fromhex(ch['before'])
        after = bytes.fromhex(ch['after'])
        hits = []
        start = 0
        while True:
            i = data.find(before, start)
            if i < 0:
                break
            hits.append(i)
            start = i + 1
        ranges = []
        if per_change:
            ev = evs[ci]
            if ev.get('kind') == 'normalized_aarch64_context' and ev.get('symbols'):
                ranges = sym_ranges(lp, set(ev['symbols']))
        else:
            ranges = all_ranges
        if ranges:
            hits = [h for h in hits if any(a <= h < b for a, b in ranges)]
        if len(hits) == 1:
            changes.append({'offset': hits[0], 'before': ch['before'], 'after': ch['after']})
        else:
            ok = False
            summary.append((rf.name, 'UNRESOLVED %d hit(s) for %s within %s' % (
                len(hits), ch['before'], 'symbols' if ranges else 'whole file')))
    if ok and changes:
        patched = bytearray(data)
        for c in changes:
            o = c['offset']; b = bytes.fromhex(c['before']); a = bytes.fromhex(c['after'])
            assert patched[o:o + len(b)] == b
            patched[o:o + len(a)] = a
        out = {
            'name': name,
            'path': path,
            'input_sha256': hashlib.sha256(data).hexdigest(),
            'output_sha256': hashlib.sha256(patched).hexdigest(),
            'changes': changes,
            'adapted_from': 'patches/donor/gem-w00-111-sp12/' + rf.name,
            'device_validated': False,
        }
        (OUT / rf.name).write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
        summary.append((rf.name, 'ok: %d change(s), offsets %s' % (
            len(changes), ', '.join(hex(c['offset']) for c in changes))))
    elif not ok and changes:
        summary.append((rf.name, 'partial only (%d/%d) - not written' % (len(changes), len(rec['changes']))))

for n, s in summary:
    print('%-45s %s' % (n, s))
