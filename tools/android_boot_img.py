#!/usr/bin/env python3
"""Pure-Python Android boot v4 / init_boot v4 / vendor_boot v4 + newc cpio repacking helpers.

Handles concatenated cpio archives and lz4 (legacy frame 0x184C2102 and lz4 frame 0x184D2204)
or gzip or uncompressed ramdisks. Used to overlay Stage-1 ramdisk files onto stock fuxi
images without hand-flashing anything.

Only standard library plus `lz4` for lz4 ramdisks.
"""
import gzip
import hashlib
import lz4.block
import lz4.frame
from pathlib import Path
import struct

VENDOR_BOOT_MAGIC = b'VNDRBOOT'
BOOT_MAGIC = b'ANDROID!'
PAGE_SIZE_DEFAULT = 4096

LZ4_LEGACY_MAGIC = 0x184C2102
LZ4_LEGACY_MAGIC_BE = b'\x02\x21\x4c\x18'
LZ4_FRAME_MAGIC_BE = b'\x04\x22\x4d\x18'
GZIP_MAGIC_BE = b'\x1f\x8b'

RAMDISK_TYPE_NAMES = {0: 'none', 1: 'platform', 2: 'recovery', 3: 'dlkm'}


def align(v, a):
    return (v + a - 1) & ~(a - 1)


def pad(blob, a):
    r = (-len(blob)) & (a - 1)
    return blob + (b'\x00' * r if r else b'')


def compress_lz4_legacy(raw, block_max=8 * 1024 * 1024):
    out = bytearray(struct.pack('<I', LZ4_LEGACY_MAGIC))
    for i in range(0, len(raw), block_max):
        chunk = raw[i:i + block_max]
        comp = lz4.block.compress(chunk, store_size=False)
        if comp is None or len(comp) >= len(chunk):
            out += struct.pack('<I', len(chunk) | 0x80000000) + chunk
        else:
            out += struct.pack('<I', len(comp)) + comp
    return bytes(out)


def decompress_ramdisk(blob):
    """Return (raw_bytes, method_str)."""
    if not blob:
        return b'', 'none'
    if blob[:2] == GZIP_MAGIC_BE:
        # decompress concatenated gzip members
        out = bytearray()
        rest = blob
        import zlib
        while rest:
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            out += d.decompress(rest) + d.flush()
            rest = d.unused_data
            if rest[:2] != GZIP_MAGIC_BE:
                break
        return bytes(out), 'gzip'
    if blob[:4] == LZ4_LEGACY_MAGIC_BE:
        off = 4
        out = bytearray()
        while off < len(blob):
            if off + 4 > len(blob):
                break
            sz = struct.unpack_from('<I', blob, off)[0]
            off += 4
            if sz & 0x80000000:
                n = sz & 0x7fffffff
                out += blob[off:off + n]
                off += n
            else:
                # uncompressed block size is 8 MiB max
                out += lz4.block.decompress(blob[off:off + sz], uncompressed_size=8 * 1024 * 1024)
                off += sz
        return bytes(out), 'lz4-legacy'
    if blob[:4] == LZ4_FRAME_MAGIC_BE:
        out = bytearray()
        rest = blob
        while rest and rest[:4] == LZ4_FRAME_MAGIC_BE:
            dec = lz4.frame.LZ4FrameDecompressor()
            chunk = dec.decompress(rest)
            out += chunk
            rest = getattr(dec, 'unused_data', b'')
            if not rest or rest[:4] != LZ4_FRAME_MAGIC_BE:
                break
        return bytes(out), 'lz4-frame'
    # uncompressed cpio?
    if blob[:6] in (b'070701', b'070702'):
        return blob, 'none'
    raise RuntimeError(f'unknown ramdisk compression magic: {blob[:8].hex()}')


def compress_ramdisk(raw, method):
    if method == 'none':
        return raw
    if method == 'gzip':
        return gzip.compress(raw, 9, mtime=0)
    if method == 'lz4-legacy':
        return compress_lz4_legacy(raw)
    if method == 'lz4-frame':
        return lz4.frame.compress(raw, compression_level=9)
    raise ValueError(method)


def parse_cpio(raw):
    """Parse (possibly concatenated) newc/crc cpio archives into list of dicts."""
    entries = []
    pos = 0
    n = len(raw)
    while pos + 110 <= n:
        # skip zero padding between concatenated archives
        if raw[pos] == 0:
            pos += 4
            continue
        if raw[pos:pos + 6] not in (b'070701', b'070702'):
            # trailing zero padding or non-cpio tail: if all remaining zeros, stop; else stop at TRAILER
            if all(b == 0 for b in raw[pos:pos + min(len(raw) - pos, 4096)]):
                break
            raise RuntimeError(f'bad cpio magic at {pos}: {raw[pos:pos+8]!r}')
        hdr = raw[pos:pos + 110]
        pos += 110
        vals = [int(hdr[6 + i * 8:6 + (i + 1) * 8], 16) for i in range(13)]
        (ino, mode, uid, gid, nlink, mtime, filesize, devmaj, devmin, rdevmaj, rdevmin, namesize, check) = vals
        name = raw[pos:pos + namesize - 1].decode('utf-8', errors='replace')
        pos = align(pos + namesize, 4)
        data = raw[pos:pos + filesize]
        pos = align(pos + filesize, 4)
        if name == 'TRAILER!!!':
            # continue parsing any concatenated cpio archive after alignment
            pos = align(pos, 4)
            continue
        entries.append({'name': name, 'mode': mode, 'uid': uid, 'gid': gid, 'data': data, 'nlink': nlink})
    return entries


def build_cpio(entries):
    out = bytearray()
    ino = 1
    for e in entries:
        name_b = e['name'].encode('utf-8') + b'\x00'
        data = e['data']
        mode = e.get('mode', 0o100644)
        uid = e.get('uid', 0)
        gid = e.get('gid', 0)
        fields = (ino, mode, uid, gid, e.get('nlink', 1), 0, len(data), 0, 0, 0, 0, len(name_b), 0)
        hdr = b'070701' + ''.join(f'{v:08x}' for v in fields).encode('ascii')
        out += hdr + name_b
        out += b'\x00' * ((-len(out)) % 4)
        out += data
        out += b'\x00' * ((-len(out)) % 4)
        ino += 1
    # TRAILER!!!
    name_b = b'TRAILER!!!\x00'
    fields = (ino, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name_b), 0)
    out += b'070701' + ''.join(f'{v:08x}' for v in fields).encode('ascii') + name_b
    out += b'\x00' * ((-len(out)) % 4)
    # pad to 512-block boundary (standard initramfs)
    out += b'\x00' * ((-len(out)) % 512)
    return bytes(out)


def merge_cpio_entries(base_entries, overlay_tree):
    """Merge overlay directory (relative paths -> files/dirs/symlinks) over base_entries."""
    result = {e['name']: dict(e) for e in base_entries}
    overlay = Path(overlay_tree)
    new_count = 0
    replaced = 0
    for p in sorted(overlay.rglob('*')):
        rel = p.relative_to(overlay).as_posix()
        if rel == '.':
            continue
        if p.is_symlink():
            data = p.readlink().target.__str__().encode() if hasattr(p, 'readlink') else str(p.readlink()).encode()
            # Python Path.readlink() on Windows for regular file paths is not symlink; handled above only for symlink
            data = str(p.readlink()).encode()
            entry = {'name': rel, 'mode': 0o120777, 'uid': 0, 'gid': 0, 'data': data}
        elif p.is_dir():
            entry = {'name': rel, 'mode': 0o040755, 'uid': 0, 'gid': 0, 'data': b''}
        else:
            entry = {'name': rel, 'mode': 0o100755 if p.name in ('init', 'busybox', 'hmos-probe', 'drm-probe') or '.so' not in p.name and not p.name.endswith(('.ko', '.cfg', '.hcb')) else 0o100644, 'uid': 0, 'gid': 0, 'data': p.read_bytes()}
        if rel in result:
            replaced += 1
            # preserve original mode for replaced files unless our entry is a script/bin
            old_mode = result[rel]['mode']
            if (old_mode & 0o170000) == (entry['mode'] & 0o170000):
                if entry['mode'] & 0o100 == 0 and old_mode & 0o100:
                    entry['mode'] = old_mode
            result[rel] = entry
        else:
            # ensure parent dir entries exist
            parts = rel.split('/')
            for k in range(1, len(parts)):
                drel = '/'.join(parts[:k])
                if drel not in result:
                    result[drel] = {'name': drel, 'mode': 0o040755, 'uid': 0, 'gid': 0, 'data': b''}
            result[rel] = entry
            new_count += 1
    return list(result.values()), new_count, replaced


def parse_vendor_boot(path):
    b = Path(path).read_bytes()
    if b[:8] != VENDOR_BOOT_MAGIC:
        raise RuntimeError('not a VNDRBOOT image')
    hdr_ver, page_size = struct.unpack_from('<II', b, 8)
    if hdr_ver != 4:
        raise RuntimeError(f'expected vendor_boot header_version 4, got {hdr_ver}')
    kernel_addr, ramdisk_addr, vendor_ramdisk_size = struct.unpack_from('<III', b, 16)
    cmdline = b[28:28 + 2048].split(b'\x00')[0]
    tags_addr = struct.unpack_from('<I', b, 2076)[0]
    name = b[2080:2096].split(b'\x00')[0]
    header_size, dtb_size = struct.unpack_from('<II', b, 2096)
    dtb_addr = struct.unpack_from('<Q', b, 2104)[0]
    table_size, entry_num, entry_size, bootconfig_size = struct.unpack_from('<4I', b, 2112)

    # AOSP mkbootimg write_vendor_boot_data order: header(pad) -> ramdisks(pad) -> dtb(pad)
    # -> table entries(pad) -> bootconfig(pad)
    header_blob = bytearray(b[:header_size])
    ramdisk_area_start = align(header_size, page_size)
    ramdisk_area = b[ramdisk_area_start:ramdisk_area_start + vendor_ramdisk_size]
    dtb_off = align(ramdisk_area_start + vendor_ramdisk_size, page_size)
    dtb = b[dtb_off:dtb_off + dtb_size]
    table_start = align(dtb_off + dtb_size, page_size)
    entries = []
    for i in range(entry_num):
        off = table_start + i * entry_size
        rsize, roff, rtype = struct.unpack_from('<III', b, off)
        rname = b[off + 12:off + 44].split(b'\x00')[0]
        bid = b[off + 44:off + 44 + 64]
        entries.append({'name': rname, 'type': rtype, 'size': rsize, 'rel_offset': roff, 'board_id_raw': bid})
    bc_off = align(table_start + table_size, page_size)
    bootconfig = b[bc_off:bc_off + bootconfig_size]

    return {
        'raw': b, 'header_blob': header_blob, 'page_size': page_size, 'header_size': header_size,
        'kernel_addr': kernel_addr, 'ramdisk_addr': ramdisk_addr, 'tags_addr': tags_addr, 'name': name,
        'cmdline': cmdline, 'dtb_addr': dtb_addr, 'dtb': dtb, 'bootconfig': bootconfig,
        'table_size': table_size, 'entry_num': entry_num, 'entry_size': entry_size,
        'table_start': table_start, 'ramdisk_area_start': ramdisk_area_start, 'ramdisk_area': ramdisk_area,
        'entries': entries,
    }


def build_vendor_boot(vinfo, out_path):
    """Rebuild vendor_boot v4 with mkbootimg-compatible layout and patched header/table sizes.

    vinfo must provide 'fragment_blobs' (list of bytes in entry order) or we concatenate entry['blob'].
    Layout produced matches AOSP mkbootimg.py:
      header padded to page_size, table padded to page_size, vendor ramdisks concatenated
      (unpadded between entries), padded to page_size, dtb padded to page_size, bootconfig padded to page_size.
    """
    page = vinfo['page_size']
    header_size = vinfo['header_size']
    header = bytearray(vinfo['header_blob'])
    entries = vinfo['entries']
    blobs = [e['blob'] for e in entries]
    total_ramdisk_bytes = sum(len(x) for x in blobs)

    table_size = len(entries) * 108
    table = bytearray()
    rel = 0
    for e, blob in zip(entries, blobs):
        bid = e['board_id_raw'][:64].ljust(64, b'\x00')
        table += struct.pack('<III', len(blob), rel, e['type'])
        table += e['name'][:31].ljust(32, b'\x00')
        table += bid
        rel += len(blob)
    table += bytes(-len(table) % page)

    # update header fields
    struct.pack_into('<I', header, 24, total_ramdisk_bytes)
    struct.pack_into('<I', header, 2096, header_size)
    struct.pack_into('<I', header, 2100, len(vinfo['dtb']))
    struct.pack_into('<Q', header, 2104, vinfo['dtb_addr'])
    struct.pack_into('<4I', header, 2112, table_size, len(entries), 108, len(vinfo['bootconfig']))

    out = bytearray(header)
    out += bytes(align(len(out), page) - len(out))
    for blob in blobs:
        out += blob
    out += bytes(align(len(out), page) - len(out))
    out += vinfo['dtb']
    out += bytes(align(len(out), page) - len(out))
    out += table
    out += bytes(align(len(out), page) - len(out))
    out += vinfo['bootconfig']
    out += bytes(align(len(out), page) - len(out))
    Path(out_path).write_bytes(bytes(out))
    return bytes(out)


def parse_boot_v4(path):
    b = Path(path).read_bytes()
    if b[:8] != BOOT_MAGIC:
        raise RuntimeError('not an ANDROID! boot image')
    kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from('<4I', b, 8)
    hdr_ver = struct.unpack_from('<I', b, 40)[0]
    if hdr_ver != 4:
        raise RuntimeError(f'expected boot header_version 4, got {hdr_ver}')
    page = 4096
    cmdline = b[44:44 + 1536].split(b'\x00')[0]
    kernel_off = align(header_size, page)
    kernel = b[kernel_off:kernel_off + kernel_size]
    ramdisk_off = align(kernel_off + kernel_size, page)
    ramdisk = b[ramdisk_off:ramdisk_off + ramdisk_size]
    return {'raw': b, 'header_blob': bytearray(b[:header_size]), 'header_size': header_size, 'page': page,
            'kernel': kernel, 'ramdisk': ramdisk, 'cmdline': cmdline, 'os_version': os_version}


def build_boot_v4(vinfo, out_path):
    page = vinfo['page']
    header = bytearray(vinfo['header_blob'])
    struct.pack_into('<I', header, 8, len(vinfo['kernel']))
    struct.pack_into('<I', header, 12, len(vinfo['ramdisk']))
    struct.pack_into('<I', header, 16, vinfo.get('os_version', struct.unpack_from('<I', header, 16)[0]))
    struct.pack_into('<I', header, 20, vinfo['header_size'])
    out = bytearray(header)
    out += bytes(align(len(out), page) - len(out))
    out += vinfo['kernel']
    out += bytes(align(len(out), page) - len(out))
    out += vinfo['ramdisk']
    out += bytes(align(len(out), page) - len(out))
    # v4 signature field in header is BOOT_IMAGE_V4_SIGNATURE_SIZE = 4096 -> AOSP appends signature_size?
    # mkbootimg write_footer: if header_version > 3 and signature_size > 0 writes signature blob; with no key mkbootimg writes no signature.
    Path(out_path).write_bytes(bytes(out))
    return bytes(out)
