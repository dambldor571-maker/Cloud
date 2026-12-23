"""Compose model-vs-reference comparison sheets from rendered views."""
import os
import numpy as np
from PIL import Image, ImageDraw
from common import ROOT


def edge(mask):
    m = mask.astype(bool)
    e = np.zeros_like(m)
    e[1:-1, 1:-1] = m[1:-1, 1:-1] & ~(m[:-2, 1:-1] & m[2:, 1:-1] & m[1:-1, :-2] & m[1:-1, 2:])
    return e


def overlay(ref_path, render_path, out_size=None):
    ref = Image.open(ref_path).convert('RGBA')
    bg = Image.new('RGBA', ref.size, (255, 255, 255, 255)); bg.alpha_composite(ref)
    ren = Image.open(render_path).convert('RGBA').resize(ref.size, Image.LANCZOS)
    a = np.array(ren)[..., 3] > 100
    e = edge(a)
    # thicken
    e2 = e.copy()
    e2[1:, :] |= e[:-1, :]; e2[:, 1:] |= e[:, :-1]
    arr = np.array(bg)
    arr[e2] = (255, 0, 0, 255)
    return Image.fromarray(arr).convert('RGB'), Image.alpha_composite(Image.new('RGBA', ren.size, (200, 205, 210, 255)), ren).convert('RGB')


def sheet(pairs, out, crop=None, scale=0.5):
    tiles = []
    for ref, ren in pairs:
        if ref is not None:
            o, r = overlay(ref, ren)
            tiles += [o, r]
        else:
            r = Image.open(ren).convert('RGBA')
            tiles.append(Image.alpha_composite(Image.new('RGBA', r.size, (200, 205, 210, 255)), r).convert('RGB'))
    if crop:
        tiles = [t.resize((887, 1774)).crop(crop) for t in tiles]
    w, h = tiles[0].size
    w2, h2 = int(w * scale), int(h * scale)
    sh = Image.new('RGB', (w2 * len(tiles), h2), (255, 255, 255))
    for i, t in enumerate(tiles):
        sh.paste(t.resize((w2, h2), Image.LANCZOS), (i * w2, 0))
    sh.save(out)
    return out
