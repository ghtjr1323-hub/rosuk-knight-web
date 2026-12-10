"""Build the 가시멧돼지 (boar) sprite sheet and put it into index.pck.

    python3 monsters/boar/build.py            # sheet + meta entry only
    python3 monsters/boar/build.py --patch    # also replace the boar in index.pck

Inputs  : monsters/boar/src/boar_<anim>.png   (approved animation strips, 112x96 cells)
Outputs : monsters/boar/boar.png              (sheet, 8 columns)
          monsters/boar/boar.meta.json        (the "boar" entry for assets/meta.json)
With --patch, index.pck and index.html (CONFIG.fileSizes) in the repo root
are rewritten with the new boar.
"""
import json
import os
import re
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'monsters', 'tools'))
import pck_patch  # noqa: E402

CW, CH = 112, 96          # cell size (game pixels, 1:1)
OX, OY = 56, 92           # feet anchor inside a cell
COLS = 8
# order = order in the sheet; enemy.gd maps idle/move/wind/atk/stun/hurt to these
ANIMS = [('idle', 4), ('walk', 8), ('paw', 4), ('charge', 8), ('stun', 4), ('hurt', 4)]

CTEX = '.godot/imported/boar.png-636530de6d9fe8a763ed3181f61b20f1.ctex'
META = 'assets/meta.json'


def build_sheet():
    frames, anims = [], {}
    for name, n in ANIMS:
        strip = Image.open(os.path.join(HERE, 'src', 'boar_%s.png' % name)).convert('RGBA')
        assert strip.size == (CW * n, CH), (name, strip.size)
        anims[name] = [len(frames), n]
        for i in range(n):
            frames.append(strip.crop((i * CW, 0, (i + 1) * CW, CH)))
    rows = (len(frames) + COLS - 1) // COLS
    sheet = Image.new('RGBA', (CW * COLS, CH * rows), (0, 0, 0, 0))
    for i, fr in enumerate(frames):
        sheet.paste(fr, ((i % COLS) * CW, (i // COLS) * CH))
    # hard alpha only (no half-transparent pixels in the game's pixel style)
    a = sheet.getchannel('A').point(lambda v: 255 if v >= 128 else 0)
    sheet.putalpha(a)
    entry = {'cw': CW, 'ch': CH, 'cols': COLS, 'rows': rows, 'n': len(frames),
             'ox': OX, 'oy': OY, 'dir': 'sprites', 'anims': anims, 'kind': 'mob'}
    return sheet, entry


def main():
    sheet, entry = build_sheet()
    sheet.save(os.path.join(HERE, 'boar.png'), optimize=True)
    with open(os.path.join(HERE, 'boar.meta.json'), 'w') as f:
        json.dump(entry, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print('sheet', sheet.size, 'frames', entry['n'], 'colors',
          len(sheet.getcolors(1 << 16) or []))
    if '--patch' not in sys.argv:
        return
    pck = os.path.join(ROOT, 'index.pck')
    data, hdr, ents = pck_patch.read_pck(pck)
    by = {e['path']: e for e in ents}
    old_ctex = pck_patch.get_file(data, hdr, by[CTEX])
    meta = pck_patch.get_file(data, hdr, by[META]).decode('utf-8')
    new_meta = pck_patch.replace_sheet_entry(meta, 'boar', entry)
    size = pck_patch.patch_pck(pck, pck, {
        CTEX: pck_patch.png_to_ctex(sheet, old_ctex),
        META: new_meta.encode('utf-8'),
    })
    html = os.path.join(ROOT, 'index.html')
    t = open(html, encoding='utf-8').read()
    t2 = re.sub(r'"index\.pck":\d+', '"index.pck":%d' % size, t)
    assert t2.count('"index.pck":%d' % size) == 1
    open(html, 'w', encoding='utf-8').write(t2)
    print('index.pck patched:', size, 'bytes')


if __name__ == '__main__':
    main()
