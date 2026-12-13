# Minimal binary glTF writer: one mesh node per gear group, PBR materials
# with base colour, normal and occlusion/roughness/metallic textures.
import json, struct
import numpy as np


def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def write_glb(path, groups, root_name, extras=None):
    blob = bytearray()
    views, accs, images, textures, mats, meshes, nodes = [], [], [], [], [], [], []

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        v = dict(buffer=0, byteOffset=len(blob), byteLength=len(data))
        if target:
            v['target'] = target
        blob.extend(data)
        views.append(v)
        return len(views) - 1

    def acc(arr, typ, comp, target, minmax=False):
        a = dict(bufferView=view(arr.tobytes(), target), componentType=comp, count=len(arr), type=typ)
        if minmax:
            a['min'] = [float(x) for x in arr.min(axis=0)]; a['max'] = [float(x) for x in arr.max(axis=0)]
        accs.append(a)
        return len(accs) - 1

    def tex(data):
        images.append(dict(bufferView=view(data), mimeType='image/jpeg'))
        textures.append(dict(sampler=0, source=len(images) - 1))
        return len(textures) - 1

    for g in groups:
        prim = dict(attributes=dict(
            POSITION=acc(g['v'].astype(np.float32), 'VEC3', 5126, 34962, True),
            NORMAL=acc(g['n'].astype(np.float32), 'VEC3', 5126, 34962)), mode=4)
        prim['indices'] = acc(g['f'].astype(np.uint32).reshape(-1), 'SCALAR', 5125, 34963)
        pbr = dict(baseColorFactor=[float(x) for x in g.get('factor', (1, 1, 1, 1))],
                   metallicFactor=float(g.get('metallic', 1.0)), roughnessFactor=float(g.get('roughness', 1.0)))
        m = dict(name=g['material'], pbrMetallicRoughness=pbr)
        if 'uv' in g:
            prim['attributes']['TEXCOORD_0'] = acc(g['uv'].astype(np.float32), 'VEC2', 5126, 34962)
            prim['attributes']['TANGENT'] = acc(g['t'].astype(np.float32), 'VEC4', 5126, 34962)
            pbr['baseColorTexture'] = dict(index=tex(g['base']))
            orm = tex(g['orm'])
            pbr['metallicRoughnessTexture'] = dict(index=orm)
            m['occlusionTexture'] = dict(index=orm, strength=1.0)
            m['normalTexture'] = dict(index=tex(g['normal']), scale=1.0)
        prim['material'] = len(mats)
        mats.append(m)
        meshes.append(dict(name=g['name'], primitives=[prim]))
        nodes.append(dict(name=g['name'], mesh=len(meshes) - 1))
    nodes.append(dict(name=root_name, children=list(range(len(groups)))))
    doc = dict(asset=dict(version='2.0', generator='Mezha infantry generator (tools/source_models/mezha_infantry)'),
               scene=0, scenes=[dict(name=root_name, nodes=[len(nodes) - 1])], nodes=nodes, meshes=meshes,
               materials=mats, accessors=accs, bufferViews=views,
               samplers=[dict(magFilter=9729, minFilter=9987, wrapS=33071, wrapT=33071)],
               buffers=[dict(byteLength=0)])
    if images:
        doc['images'] = images; doc['textures'] = textures
    if extras:
        doc['scenes'][0]['extras'] = extras
    while len(blob) % 4:
        blob.append(0)
    doc['buffers'][0]['byteLength'] = len(blob)
    js = json.dumps(doc, separators=(',', ':')).encode()
    js += b' ' * ((4 - len(js) % 4) % 4)
    with open(path, 'wb') as fh:
        fh.write(struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(blob)))
        fh.write(struct.pack('<I4s', len(js), b'JSON')); fh.write(js)
        fh.write(struct.pack('<I4s', len(blob), b'BIN\x00')); fh.write(bytes(blob))
