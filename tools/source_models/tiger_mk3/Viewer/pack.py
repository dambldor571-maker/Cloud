"""Repack a GLB for the web viewer: textures become separate image files, the geometry
buffer goes base64 into one JSON file ({"gltf": ..., "bin": ...})."""
import base64, json, os, struct, sys

def read_glb(path):
    d = open(path, "rb").read()
    assert d[:4] == b"glTF"
    n, _ = struct.unpack("<I4s", d[12:20])
    js = json.loads(d[20:20 + n])
    o = 20 + n
    m, _ = struct.unpack("<I4s", d[o:o + 8])
    return js, d[o + 8:o + 8 + m]

def pack(src, level, out, replace=None):
    js, bin_ = read_glb(src)
    views = js["bufferViews"]
    img_views = set()
    for im in js.get("images", []):
        bv = views[im.pop("bufferView")]
        img_views.add(id(bv))
        data = bin_[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]]
        ext = "png" if im.get("mimeType") == "image/png" else "jpg"
        short = im["name"].replace("Tiger_MkIII_", "").lower()
        name = "tex/%s_%s.%s" % (level, short, ext)
        if replace and im["name"] in replace:
            data = open(replace[im["name"]], "rb").read()
        open(os.path.join(out, name), "wb").write(data)
        im["uri"] = name
        im.pop("mimeType", None)
        print("  ", name, len(data))
    keep, remap, chunks, off = [], {}, [], 0
    for i, bv in enumerate(views):
        if id(bv) in img_views:
            continue
        data = bin_[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]]
        pad = (-off) % 4
        chunks.append(b"\0" * pad + data)
        off += pad
        nb = dict(bv); nb["byteOffset"] = off; nb["buffer"] = 0
        off += len(data)
        remap[i] = len(keep); keep.append(nb)
    for a in js["accessors"]:
        if "bufferView" in a:
            a["bufferView"] = remap[a["bufferView"]]
        assert "sparse" not in a
    js["bufferViews"] = keep
    blob = b"".join(chunks)
    js["buffers"] = [{"byteLength": len(blob)}]
    p = os.path.join(out, "models/%s.json" % level)
    json.dump({"gltf": js, "bin": base64.b64encode(blob).decode()}, open(p, "w"), separators=(",", ":"))
    print(level, "geometry", len(blob), "json file", os.path.getsize(p))

if __name__ == "__main__":
    T = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "")
    out = sys.argv[1]
    os.makedirs(os.path.join(out, "models"), exist_ok=True)
    os.makedirs(os.path.join(out, "tex"), exist_ok=True)
    pack(T + "Model/Tiger_MkIII_Master.glb", "master", out,
         replace={"Tiger_MkIII_Airframe_Normal": T + "Textures/Tiger_MkIII_Airframe_Normal_4k.png"})
    for l in "012":
        pack(T + "Game/Tiger_MkIII_LOD%s.glb" % l, "lod" + l, out)
