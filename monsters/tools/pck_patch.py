"""Godot 4 PCK patch tools for the 로슥기사 web build (index.pck).

The repository only holds the exported web build, so a new monster sprite
is put into the game by replacing files inside index.pck:

  * the imported texture  .godot/imported/<name>.png-<hash>.ctex
  * the sheet entry in    assets/meta.json

How the patch works: the original bytes are left untouched, the new file
data is appended at the end, followed by a fresh directory, and the header's
directory offset is pointed at it. Re-running on an already patched pck
works the same way (the dead bytes from the previous patch stay behind).

Usage as a library:
    from pck_patch import read_pck, patch_pck, png_to_ctex
"""
import hashlib
import io
import struct

from PIL import Image

ALIGN = 32  # Godot aligns file data in packs; keep new data aligned too


def read_pck(path):
    """Return (header dict, list of entries) of a GDPC pack (format 2..4)."""
    with open(path, 'rb') as f:
        data = f.read()
    magic, ver, maj, mi, pa = struct.unpack_from('<4sIIII', data, 0)
    assert magic == b'GDPC', 'not a Godot pack'
    assert ver >= 3, 'pack format %d not supported' % ver
    flags, fbase, dirofs = struct.unpack_from('<IQQ', data, 20)
    assert flags & 1 == 0, 'encrypted packs are not supported'
    p = dirofs
    n, = struct.unpack_from('<I', data, p)
    p += 4
    ents = []
    for _ in range(n):
        ln, = struct.unpack_from('<I', data, p)
        p += 4
        name = data[p:p + ln].rstrip(b'\0').decode()
        p += ln
        ofs, size = struct.unpack_from('<QQ', data, p)
        p += 16
        md5 = data[p:p + 16]
        p += 16
        fl, = struct.unpack_from('<I', data, p)
        p += 4
        ents.append({'path': name, 'ofs': ofs, 'size': size, 'md5': md5, 'flags': fl})
    hdr = {'ver': ver, 'godot': (maj, mi, pa), 'flags': flags, 'file_base': fbase, 'dir_ofs': dirofs}
    return data, hdr, ents


def get_file(data, hdr, ent):
    o = hdr['file_base'] + ent['ofs']
    return data[o:o + ent['size']]


def patch_pck(src, dst, replace, add=None):
    """Write dst = src with files replaced and added.

    replace = {res_path: bytes} for files already in the pack,
    add     = {res_path: bytes} for files that may be new (replaced if present).
    """
    data, hdr, ents = read_pck(src)
    names = {e['path'] for e in ents}
    missing = set(replace) - names
    assert not missing, 'not in pack: %s' % sorted(missing)
    replace = dict(replace)
    for path, blob in (add or {}).items():
        replace[path] = blob
        if path not in names:
            ents.append({'path': path, 'ofs': 0, 'size': 0, 'md5': b'\0' * 16, 'flags': 0})
    out = bytearray(data)
    for e in ents:
        if e['path'] in replace:
            while len(out) % ALIGN:
                out += b'\0'
            blob = replace[e['path']]
            e['ofs'] = len(out) - hdr['file_base']
            e['size'] = len(blob)
            e['md5'] = hashlib.md5(blob).digest()
            out += blob
    while len(out) % ALIGN:
        out += b'\0'
    dirofs = len(out)
    d = bytearray(struct.pack('<I', len(ents)))
    for e in ents:
        pb = e['path'].encode()
        pb += b'\0' * ((4 - len(pb) % 4) % 4)  # Godot pads names to 4 bytes
        d += struct.pack('<I', len(pb)) + pb
        d += struct.pack('<QQ', e['ofs'], e['size']) + e['md5'] + struct.pack('<I', e['flags'])
    out += d
    struct.pack_into('<Q', out, 32, dirofs)
    with open(dst, 'wb') as f:
        f.write(out)
    return len(out)


def png_to_ctex(img, like):
    """Encode an RGBA image as a Godot 4 CompressedTexture2D (.ctex).

    `like` is the original .ctex bytes; its header flags are kept so the
    texture imports the same way (lossless WebP, no mipmaps, RGBA8).
    """
    assert like[:4] == b'GST2'
    ver, w0, h0, tflags, mip_limit = struct.unpack_from('<IIIIi', like, 4)
    data_format, = struct.unpack_from('<I', like, 36)
    assert data_format == 2, 'expected a WebP-stored texture'
    _, _, mips, fmt = struct.unpack_from('<HHII', like, 40)
    assert mips == 0
    img = img.convert('RGBA')
    w, h = img.size
    buf = io.BytesIO()
    img.save(buf, 'WEBP', lossless=True, quality=100, method=6, exact=True)
    webp = buf.getvalue()
    hdr = struct.pack('<4sIIIIi', b'GST2', ver, w, h, tflags, mip_limit)
    hdr += b'\0' * 12  # reserved
    hdr += struct.pack('<IHHII', data_format, w, h, mips, fmt)
    hdr += struct.pack('<I', len(webp))
    return hdr + webp


def replace_sheet_entry(meta_text, name, entry):
    """Replace "<name>": {...} inside meta.json text, keeping every other byte.

    meta.json is written one token per line without indentation, so the new
    entry is written in that same style.
    """
    import json
    key = '"%s": {' % name
    sheets = meta_text.index('"sheets": {')
    i = meta_text.index(key, sheets)
    j = i + len(key) - 1
    depth = 0
    for k in range(j, len(meta_text)):
        c = meta_text[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                break
    new = '"%s": %s' % (name, json.dumps(entry, indent=0, ensure_ascii=False))
    out = meta_text[:i] + new + meta_text[k + 1:]
    assert json.loads(out)['sheets'][name] == entry
    return out


def add_autoload(project_binary, name, res_path):
    """Return project.binary with autoload/<name> = "*<res_path>" (added at the end, or updated)."""
    d = project_binary
    assert d[:4] == b'ECFG'
    n, = struct.unpack_from('<I', d, 4)
    o, items = 8, []
    for _ in range(n):
        kl, = struct.unpack_from('<I', d, o)
        k = d[o + 4:o + 4 + kl]
        o += 4 + kl
        vl, = struct.unpack_from('<I', d, o)
        v = d[o + 4:o + 4 + vl]
        o += 4 + vl
        items.append((k, v))
    assert o == len(d)
    s = ('*' + res_path).encode()
    val = struct.pack('<II', 4, len(s)) + s + b'\0' * ((4 - len(s) % 4) % 4)  # Variant STRING
    key = ('autoload/' + name).encode()
    items = [(k, v) for k, v in items if k != key] + [(key, val)]
    out = bytearray(b'ECFG' + struct.pack('<I', len(items)))
    for k, v in items:
        out += struct.pack('<I', len(k)) + k + struct.pack('<I', len(v)) + v
    return bytes(out)
