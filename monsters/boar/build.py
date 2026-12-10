"""Build the 가시멧돼지 (boar) sprite sheet.

    python3 monsters/boar/build.py     # sheet + meta entry
    python3 monsters/apply.py          # put everything into index.pck

Inputs  : monsters/boar/src65/boar_<anim>.png (game size, 73x62 cells: the approved
          112x96 strips in src/ shrunk to 65% frame by frame with PixelLab /resize)
Outputs : monsters/boar/boar.png              (sheet, 8 columns)
          monsters/boar/boar.meta.json        (the "boar" entry for assets/meta.json)
"""
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

SRC = 'src65'
CW, CH = 73, 62           # cell size (game pixels, 1:1)
OX, OY = 36, 60           # feet anchor inside a cell
COLS = 8
# order = order in the sheet; enemy.gd maps idle/move/wind/atk/stun/hurt to these
ANIMS = [('idle', 4), ('walk', 8), ('paw', 4), ('charge', 8), ('stun', 4), ('hurt', 4)]

# where the sheet lives inside index.pck
CTEX = '.godot/imported/boar.png-636530de6d9fe8a763ed3181f61b20f1.ctex'


def build_sheet():
    frames, anims = [], {}
    for name, n in ANIMS:
        strip = Image.open(os.path.join(HERE, SRC, 'boar_%s.png' % name)).convert('RGBA')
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


if __name__ == '__main__':
    main()
