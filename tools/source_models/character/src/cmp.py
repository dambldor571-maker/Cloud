import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import preview
from common import ROOT
OUT = os.environ.get('CHAR_OUT', '/tmp/claude-0/s/989662136128/scratchpad/out')
CROPS = {'head': {'front': (270, 90, 620, 440), 'sidearm': (60, 70, 410, 420), 'side': (252, 70, 602, 420), 'q34': (250, 90, 600, 440)},
         'torso': {'front': (140, 380, 750, 990), 'sidearm': (20, 380, 630, 990), 'side': (212, 380, 822, 990)},
         'legs': {'front': (140, 880, 750, 1774), 'sidearm': (0, 880, 610, 1774)}}
what = sys.argv[1]; views = sys.argv[2:]
tiles = []
from PIL import Image
for v in views:
    o, r = preview.overlay(os.path.join(ROOT, 'refs', f'{v}.png'), os.path.join(OUT, f'v_{v}.png'))
    c = CROPS[what][v]
    for t in (o, r):
        t = t.crop(c); s = 640.0 / t.size[0]
        tiles.append(t.resize((640, int(t.size[1] * s)), Image.LANCZOS))
sh = Image.new('RGB', (640 * len(tiles), tiles[0].size[1]), (255, 255, 255))
for i, t in enumerate(tiles):
    sh.paste(t, (640 * i, 0))
sh.save(os.path.join(OUT, f'cmp_{what}.png'))
