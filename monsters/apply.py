"""Put the monster session's work into the web build (index.pck).

    python3 monsters/apply.py

Safe to run again, also after index.pck was rebuilt or changed by other work:
it only touches the files listed here, and index.html's index.pck size.

  * monster sheets: the imported texture + the entry in assets/meta.json
  * game scripts in monsters/game/scripts/ (added as res://scripts/<name>)
  * project.binary: one autoload, MonsterFX = res://scripts/monster_fx.gd
    (existing scripts are not changed)
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, 'tools'))
sys.path.insert(0, os.path.join(HERE, 'boar'))
import pck_patch  # noqa: E402
import build as boar  # noqa: E402

META = 'assets/meta.json'
PROJECT = 'project.binary'


def main(pck=os.path.join(ROOT, 'index.pck'), html=os.path.join(ROOT, 'index.html')):
    data, hdr, ents = pck_patch.read_pck(pck)
    by = {e['path']: e for e in ents}

    # sheets
    replace = {}
    meta = pck_patch.get_file(data, hdr, by[META]).decode('utf-8')
    sheet, entry = boar.build_sheet()
    replace[boar.CTEX] = pck_patch.png_to_ctex(sheet, pck_patch.get_file(data, hdr, by[boar.CTEX]))
    meta = pck_patch.replace_sheet_entry(meta, 'boar', entry)
    replace[META] = meta.encode('utf-8')

    # scripts
    add = {}
    sdir = os.path.join(HERE, 'game', 'scripts')
    for name in sorted(os.listdir(sdir)):
        if name.endswith('.gd'):
            with open(os.path.join(sdir, name), 'rb') as f:
                add['scripts/' + name] = f.read()
    replace[PROJECT] = pck_patch.add_autoload(
        pck_patch.get_file(data, hdr, by[PROJECT]), 'MonsterFX', 'res://scripts/monster_fx.gd')

    size = pck_patch.patch_pck(pck, pck, replace, add)
    if html:
        t = open(html, encoding='utf-8').read()
        t2 = re.sub(r'"index\.pck":\d+', '"index.pck":%d' % size, t)
        assert t2.count('"index.pck":%d' % size) == 1
        open(html, 'w', encoding='utf-8').write(t2)
    print('index.pck:', size, 'bytes;', 'replaced', sorted(replace), 'added', sorted(add))


if __name__ == '__main__':
    main(*sys.argv[1:])
