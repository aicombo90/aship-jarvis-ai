#!/usr/bin/env python3
"""Procedural black Indian village goat (Bengal goat) GLB builder.

Self-contained: numpy + PIL only. Run it and it writes goat-black-model.glb and
goat-black-model-preview.png next to this script, so the GLB can be regenerated
from a GitHub checkout.

Model conventions (for the game):
  - Y up, goat faces +Z, origin at ground centre under the body, hooves at y=0.
  - Leg_FL/FR/RL/RR are single nodes whose origin is the shoulder/hip pivot,
    so rotating a leg node about X swings it for a walking cycle.
  - Head is a node pivoting at the neck; ears, horns, muzzle and eyes are
    children of Head and follow it. Tail pivots at its base.
"""
import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT_GLB = HERE / "goat-black-model.glb"
OUT_PNG = HERE / "goat-black-model-preview.png"

# name -> (sRGB colour, roughness, metallic)
MATERIALS = {
    "hide_black":   ((0.15, 0.14, 0.14), 0.85, 0.0),
    "hide_charcoal": ((0.21, 0.20, 0.19), 0.88, 0.0),
    "patch_white":  ((0.94, 0.93, 0.90), 0.85, 0.0),
    "patch_cream":  ((0.86, 0.82, 0.74), 0.85, 0.0),
    "muzzle":       ((0.34, 0.32, 0.32), 0.55, 0.0),
    "inner_ear":    ((0.78, 0.55, 0.52), 0.80, 0.0),
    "udder_pink":   ((0.63, 0.51, 0.49), 0.75, 0.0),
    "horn_dark":    ((0.17, 0.16, 0.15), 0.45, 0.0),
    "hoof_dark":    ((0.08, 0.075, 0.07), 0.40, 0.0),
    "eye_black":    ((0.03, 0.025, 0.025), 0.25, 0.0),
    "eye_shine":    ((0.98, 0.98, 0.98), 0.20, 0.0),
    "tuft_white":   ((0.94, 0.93, 0.90), 0.95, 0.0),
    "patch_grey":   ((0.78, 0.76, 0.72), 0.85, 0.0),
    "beard_dark":   ((0.10, 0.09, 0.09), 0.95, 0.0),
    "eye_amber":    ((0.72, 0.48, 0.18), 0.30, 0.0),
}


def rot_matrix(rx=0.0, ry=0.0, rz=0.0):
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], float)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], float)
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], float)
    return Rz @ Ry @ Rx


class Geo:
    """Triangle soup builder: ellipsoids, tubes and lofted rings."""

    def __init__(self):
        self.v = []
        self.f = []

    def add(self, verts, faces):
        verts = [np.asarray(x, float) for x in verts]
        faces = [tuple(x) for x in faces]
        if faces:  # flip winding if the signed volume says faces point inward
            c = np.mean(verts, axis=0)
            vol = 0.0
            for a, b, d in faces:
                vol += np.dot(verts[a] - c, np.cross(verts[b] - c, verts[d] - c))
            if vol < 0:
                faces = [(a, d, b) for a, b, d in faces]
        off = len(self.v)
        self.v.extend(verts)
        self.f.extend([(a + off, b + off, d + off) for a, b, d in faces])
        return self

    def ellipsoid(self, center, radii, rot=(0, 0, 0), lat=18, lon=24, power=1.0):
        center = np.asarray(center, float)
        radii = np.asarray(radii, float)
        R = rot_matrix(*rot)
        verts = []
        for i in range(lat + 1):
            theta = math.pi * i / lat
            for j in range(lon):
                phi = 2 * math.pi * j / lon
                u = np.array([math.sin(theta) * math.cos(phi), math.cos(theta),
                              math.sin(theta) * math.sin(phi)])
                if power != 1.0:
                    u = np.sign(u) * (np.abs(u) ** power)
                verts.append(center + R @ (u * radii))
        faces = []
        for i in range(lat):
            for j in range(lon):
                a = i * lon + j
                b = i * lon + (j + 1) % lon
                c = (i + 1) * lon + j
                d = (i + 1) * lon + (j + 1) % lon
                faces.append((a, c, b))
                faces.append((b, c, d))
        return self.add(verts, faces)

    def rounded_box(self, center, size, rot=(0, 0, 0)):
        return self.ellipsoid(center, np.asarray(size, float) / 2, rot=rot,
                              lat=16, lon=22, power=0.62)

    def tube(self, p1, p2, r1, r2=None, seg=18, cap=True, ellipse=(1.0, 1.0)):
        if r2 is None:
            r2 = r1
        p1 = np.asarray(p1, float)
        p2 = np.asarray(p2, float)
        axis = p2 - p1
        axis = axis / np.linalg.norm(axis)
        helper = np.array([0, 0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0, 0])
        u = np.cross(axis, helper)
        u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        verts = []
        for p, r in [(p1, r1), (p2, r2)]:
            for j in range(seg):
                a = 2 * math.pi * j / seg
                verts.append(p + (u * math.cos(a) * ellipse[0]
                                  + v * math.sin(a) * ellipse[1]) * r)
        faces = []
        for j in range(seg):
            a = j
            b = (j + 1) % seg
            c = seg + j
            d = seg + (j + 1) % seg
            faces.append((a, b, c))
            faces.append((b, d, c))
        self.add(verts, faces)
        if cap:
            self.ellipsoid(p1, (r1, r1, r1), lat=10, lon=seg)
            self.ellipsoid(p2, (r2, r2, r2), lat=10, lon=seg)
        return self

    def chain(self, points, radii, seg=16, ellipse=(1.0, 1.0)):
        """Tapered tube through several points (horns, tail, dewlap edge)."""
        for i in range(len(points) - 1):
            self.tube(points[i], points[i + 1], radii[i], radii[i + 1],
                      seg=seg, ellipse=ellipse)
        return self

    def rings_z(self, profile, seg=30):
        """Loft along Z. profile entries: (z, radius_x, radius_y, y_centre)."""
        verts = []
        for z, rx, ry, yc in profile:
            for j in range(seg):
                a = 2 * math.pi * j / seg
                verts.append([rx * math.cos(a), yc + ry * math.sin(a), z])
        faces = []
        for i in range(len(profile) - 1):
            for j in range(seg):
                a = i * seg + j
                b = i * seg + (j + 1) % seg
                c = (i + 1) * seg + j
                d = (i + 1) * seg + (j + 1) % seg
                faces.append((a, b, c))
                faces.append((b, d, c))
        z0, _, _, y0 = profile[0]
        z1, _, _, y1 = profile[-1]
        cb = len(verts)
        verts.append([0, y0, z0])
        ct = len(verts)
        verts.append([0, y1, z1])
        last = (len(profile) - 1) * seg
        for j in range(seg):
            faces.append((cb, (j + 1) % seg, j))
            faces.append((ct, last + j, last + (j + 1) % seg))
        return self.add(verts, faces)


# A part = one node. primitives: list of (material, Geo in world coords).
# origin is the node pivot; vertices are stored relative to it in the GLB.
parts = []


def part(name, origin, primitives, parent=None):
    prims = [(mat, np.array(g.v, float), g.f) for mat, g in primitives]
    parts.append({"name": name, "origin": np.asarray(origin, float),
                  "parent": parent, "prims": prims})


# ---------------------------------------------------------------- body
body = Geo()
body.rings_z([
    (-0.47, 0.055, 0.09, 0.60),
    (-0.43, 0.115, 0.155, 0.59),
    (-0.34, 0.150, 0.190, 0.58),
    (-0.18, 0.168, 0.205, 0.57),
    (0.02, 0.172, 0.210, 0.57),
    (0.20, 0.165, 0.205, 0.58),
    (0.34, 0.148, 0.195, 0.60),
    (0.44, 0.115, 0.165, 0.62),
    (0.50, 0.065, 0.115, 0.64),
], seg=30)
body.ellipsoid((0, 0.47, -0.02), (0.150, 0.145, 0.34))       # belly
body.ellipsoid((0, 0.52, 0.32), (0.135, 0.175, 0.17))        # chest
body.ellipsoid((0, 0.58, -0.37), (0.140, 0.180, 0.15))       # rump
# slim neck rising to the head (no hump, no dewlap - that is the cow)
body.tube((0, 0.62, 0.34), (0, 0.80, 0.58), 0.125, 0.085, seg=20, ellipse=(0.80, 1.0))
body.ellipsoid((0, 0.71, 0.46), (0.10, 0.145, 0.14))
body.ellipsoid((0, 0.50, 0.44), (0.085, 0.13, 0.10))         # throat / brisket

# white + cream patches on the black hide, flattened shapes just proud of it
patches_white = Geo()
patches_cream = Geo()
patch_defs = [
    # (geo, side, y, z, ry, rz, tilt)
    ("b", 1, 0.62, -0.20, 0.115, 0.17, 0.25),
    ("k", 1, 0.52, 0.16, 0.085, 0.12, -0.35),
    ("k", -1, 0.64, 0.02, 0.125, 0.19, -0.20),
    ("b", -1, 0.50, -0.32, 0.080, 0.11, 0.40),
    ("b", 1, 0.70, 0.36, 0.060, 0.09, 0.30),
    ("k", -1, 0.68, -0.40, 0.065, 0.08, -0.25),
]
for kind, s, y, z, ry, rz, tilt in patch_defs:
    g = patches_white if kind == "b" else patches_cream
    g.ellipsoid((s * 0.150, y, z), (0.026, ry, rz), rot=(tilt, 0, 0),
                lat=16, lon=22)
part("Body", (0, 0, 0), [("hide_black", body), ("patch_white", patches_white),
                          ("patch_cream", patches_cream)])

# ---------------------------------------------------------------- head
head = Geo()
head.ellipsoid((0, 0.865, 0.66), (0.082, 0.100, 0.105))      # skull
head.ellipsoid((0, 0.915, 0.70), (0.075, 0.070, 0.085))      # forehead
head.tube((0, 0.88, 0.68), (0, 0.795, 0.86), 0.072, 0.050, seg=18,
          ellipse=(0.85, 1.0))                                # long narrow face
head.ellipsoid((0, 0.745, 0.78), (0.055, 0.052, 0.10))       # jaw
for s in (-1, 1):                                             # cheeks
    head.ellipsoid((s * 0.055, 0.815, 0.72), (0.038, 0.060, 0.070))
head_patch = Geo()                                            # white blaze down the forehead
head_patch.ellipsoid((0, 0.905, 0.725), (0.030, 0.075, 0.055), rot=(0.35, 0, 0), lat=14, lon=18)
part("Head", (0, 0.78, 0.56), [("hide_black", head), ("patch_white", head_patch)],
     parent="Body")

muzzle = Geo()
muzzle.ellipsoid((0, 0.775, 0.885), (0.052, 0.045, 0.055))
muzzle.ellipsoid((0, 0.745, 0.865), (0.045, 0.035, 0.050))
nostrils = Geo()
for s in (-1, 1):
    nostrils.ellipsoid((s * 0.026, 0.785, 0.930), (0.014, 0.009, 0.009),
                       rot=(0, s * 0.4, 0), lat=8, lon=12)
nostrils.tube((-0.026, 0.735, 0.915), (0.026, 0.735, 0.915), 0.004, seg=8)
part("Muzzle", (0, 0.775, 0.86), [("muzzle", muzzle), ("horn_dark", nostrils)],
     parent="Head")

beard = Geo()  # chin beard - the goat signature
beard.chain([(0, 0.730, 0.830), (0, 0.655, 0.845), (0, 0.585, 0.840)],
            [0.026, 0.020, 0.007], seg=12, ellipse=(0.75, 1.0))
beard.ellipsoid((0, 0.665, 0.842), (0.022, 0.055, 0.026))
part("Beard", (0, 0.730, 0.830), [("beard_dark", beard)], parent="Head")

for side, s in [("L", -1), ("R", 1)]:
    ear = Geo()  # long drooping Bengal-goat ear, hanging down beside the face
    ear.ellipsoid((s * 0.155, 0.760, 0.630), (0.115, 0.030, 0.055),
                  rot=(0.08, s * -0.10, s * -0.85))
    ear.ellipsoid((s * 0.070, 0.855, 0.640), (0.050, 0.035, 0.045),
                  rot=(0, 0, s * -0.5))
    inner = Geo()
    inner.ellipsoid((s * 0.160, 0.765, 0.660), (0.088, 0.018, 0.036),
                    rot=(0.08, s * -0.10, s * -0.85), lat=10, lon=16)
    part(f"Ear_{side}", (s * 0.070, 0.855, 0.640),
         [("hide_black", ear), ("inner_ear", inner)], parent="Head")

    horn = Geo()  # short horn curving up and back over the neck
    horn.chain([(s * 0.042, 0.945, 0.640), (s * 0.058, 1.005, 0.595),
                (s * 0.064, 1.020, 0.515), (s * 0.060, 0.995, 0.445),
                (s * 0.054, 0.955, 0.405)],
               [0.021, 0.018, 0.014, 0.010, 0.005], seg=14)
    part(f"Horn_{side}", (s * 0.042, 0.945, 0.640), [("horn_dark", horn)],
         parent="Head")

    eye = Geo()  # amber eye with horizontal pupil hint
    eye.ellipsoid((s * 0.068, 0.880, 0.745), (0.016, 0.020, 0.020), lat=12, lon=16)
    pupil = Geo()
    pupil.ellipsoid((s * 0.080, 0.880, 0.748), (0.007, 0.006, 0.016), lat=8, lon=12)
    shine = Geo()
    shine.ellipsoid((s * 0.079, 0.890, 0.758), (0.005, 0.005, 0.005), lat=8, lon=10)
    part(f"Eye_{side}", (s * 0.068, 0.880, 0.745),
         [("eye_amber", eye), ("eye_black", pupil), ("eye_shine", shine)],
         parent="Head")

# ---------------------------------------------------------------- legs
def make_leg(name, sx, front):
    if front:
        hip = (sx * 0.105, 0.54, 0.30)
        knee = (sx * 0.108, 0.29, 0.305)
        fetlock = (sx * 0.108, 0.10, 0.305)
        hoof_c = (sx * 0.108, 0.032, 0.325)
        upper_r, lower_r = (0.058, 0.036), (0.034, 0.026)
    else:
        hip = (sx * 0.115, 0.56, -0.31)
        knee = (sx * 0.125, 0.31, -0.385)     # hock
        fetlock = (sx * 0.120, 0.10, -0.345)
        hoof_c = (sx * 0.120, 0.032, -0.325)
        upper_r, lower_r = (0.082, 0.038), (0.034, 0.026)
    leg = Geo()
    leg.tube(hip, knee, upper_r[0], upper_r[1], seg=16, ellipse=(0.85, 1.0))
    sock_top = tuple(k + (f - k) * 0.55 for k, f in zip(knee, fetlock))
    leg.tube(knee, sock_top, lower_r[0], 0.030, seg=14)
    sock = Geo()  # white sock on the lower leg
    sock.tube(sock_top, fetlock, 0.030, lower_r[1], seg=14)
    leg.ellipsoid(knee, (0.034, 0.040, 0.040))
    if not front:  # thigh mass blending into the rump
        leg.ellipsoid((sx * 0.12, 0.46, -0.33), (0.068, 0.135, 0.11), rot=(0.15, 0, 0))
    else:          # shoulder mass
        leg.ellipsoid((sx * 0.105, 0.47, 0.30), (0.055, 0.11, 0.09))
    hoof = Geo()   # cloven hoof: two toes
    for dx in (-0.020, 0.020):
        hoof.rounded_box((hoof_c[0] + dx, hoof_c[1], hoof_c[2]), (0.038, 0.064, 0.085))
        hoof.ellipsoid((hoof_c[0] + dx, 0.026, hoof_c[2] + 0.038),
                       (0.018, 0.026, 0.022), lat=10, lon=12)
    part(name, hip, [("hide_black", leg), ("patch_white", sock), ("hoof_dark", hoof)])


make_leg("Leg_FL", -1, True)
make_leg("Leg_FR", 1, True)
make_leg("Leg_RL", -1, False)
make_leg("Leg_RR", 1, False)

# ---------------------------------------------------------------- udder + tail
udder = Geo()
udder.ellipsoid((0, 0.345, -0.30), (0.075, 0.070, 0.095))
for dx in (-0.035, 0.035):
    udder.tube((dx, 0.30, -0.30), (dx, 0.225, -0.30), 0.016, 0.011, seg=10)
part("Udder", (0, 0.40, -0.30), [("udder_pink", udder)])

tail = Geo()  # short tail carried upright, flicking up over the rump
tail.chain([(0, 0.695, -0.455), (0, 0.785, -0.510), (0, 0.865, -0.505),
            (0, 0.915, -0.465)],
           [0.026, 0.021, 0.017, 0.011], seg=12)
tuft = Geo()
tuft.ellipsoid((0, 0.905, -0.470), (0.026, 0.055, 0.026))
part("Tail", (0, 0.695, -0.455), [("hide_charcoal", tail), ("tuft_white", tuft)])


# ---------------------------------------------------------------- GLB write
def normals(verts, faces):
    n = np.zeros_like(verts)
    for a, b, c in faces:
        cr = np.cross(verts[b] - verts[a], verts[c] - verts[a])
        n[a] += cr
        n[b] += cr
        n[c] += cr
    ln = np.linalg.norm(n, axis=1)
    ln[ln == 0] = 1
    return n / ln[:, None]


def srgb_to_linear(c):
    return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4)
                 for x in c)


material_names = list(MATERIALS.keys())
gltf = {
    "asset": {"version": "2.0", "generator": "Rohit procedural black goat builder"},
    "scene": 0,
    "scenes": [{"name": "Black Bengal Goat", "nodes": []}],
    "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [],
    "buffers": [{"byteLength": 0}],
}
for name in material_names:
    rgb, rough, metal = MATERIALS[name]
    gltf["materials"].append({
        "name": name,
        "pbrMetallicRoughness": {"baseColorFactor": [*srgb_to_linear(rgb), 1.0],
                                 "metallicFactor": metal, "roughnessFactor": rough},
    })

binary = bytearray()


def add_buffer(data, target=None):
    while len(binary) % 4:
        binary.append(0)
    off = len(binary)
    binary.extend(data)
    view = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
    if target:
        view["target"] = target
    gltf["bufferViews"].append(view)
    return len(gltf["bufferViews"]) - 1


node_index = {}
for p in parts:
    prims = []
    for mat, verts, faces in p["prims"]:
        local = verts - p["origin"]
        norms = normals(verts, faces)
        idxs = np.array(faces, dtype="<u4").reshape(-1)
        pv = add_buffer(local.astype("<f4").tobytes(), 34962)
        nv = add_buffer(norms.astype("<f4").tobytes(), 34962)
        iv = add_buffer(idxs.tobytes(), 34963)
        pa = len(gltf["accessors"])
        gltf["accessors"].append({
            "bufferView": pv, "componentType": 5126, "count": len(local),
            "type": "VEC3", "min": local.min(axis=0).tolist(),
            "max": local.max(axis=0).tolist()})
        gltf["accessors"].append({"bufferView": nv, "componentType": 5126,
                                  "count": len(local), "type": "VEC3"})
        gltf["accessors"].append({"bufferView": iv, "componentType": 5125,
                                  "count": len(idxs), "type": "SCALAR"})
        prims.append({"attributes": {"POSITION": pa, "NORMAL": pa + 1},
                      "indices": pa + 2,
                      "material": material_names.index(mat), "mode": 4})
    mesh_idx = len(gltf["meshes"])
    gltf["meshes"].append({"name": p["name"], "primitives": prims})
    node_index[p["name"]] = len(gltf["nodes"])
    gltf["nodes"].append({"name": p["name"], "mesh": mesh_idx})

origins = {p["name"]: p["origin"] for p in parts}
for p in parts:
    node = gltf["nodes"][node_index[p["name"]]]
    if p["parent"]:
        node["translation"] = (p["origin"] - origins[p["parent"]]).tolist()
        parent_node = gltf["nodes"][node_index[p["parent"]]]
        parent_node.setdefault("children", []).append(node_index[p["name"]])
    else:
        node["translation"] = p["origin"].tolist()
        gltf["scenes"][0]["nodes"].append(node_index[p["name"]])

gltf["buffers"][0]["byteLength"] = len(binary)
json_bytes = json.dumps(gltf, separators=(",", ":")).encode()
json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
bin_bytes = bytes(binary)
bin_bytes += b"\x00" * ((4 - len(bin_bytes) % 4) % 4)
total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
with open(OUT_GLB, "wb") as f:
    f.write(struct.pack("<III", 0x46546C67, 2, total))
    f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
    f.write(json_bytes)
    f.write(struct.pack("<II", len(bin_bytes), 0x004E4942))
    f.write(bin_bytes)


# ---------------------------------------------------------------- preview
def render(cam_dir, W=900, H=640):
    """Orthographic painter render looking along cam_dir (toward the goat)."""
    forward = np.asarray(cam_dir, float)
    forward /= np.linalg.norm(forward)
    right = np.cross(np.array([0, 1.0, 0]), forward)
    right /= np.linalg.norm(right)
    up = np.cross(forward, right)
    centre = np.array([0, 0.50, 0.14])
    scale = min(W / 1.95, H / 1.30)
    img = Image.new("RGB", (W, H), (240, 244, 238))
    draw = ImageDraw.Draw(img)
    # ground shadow
    gy = H / 2 - (0 - centre[1]) * scale
    draw.ellipse([W * 0.14, gy - 16, W * 0.86, gy + 22], fill=(205, 214, 198))
    light = np.array([0.45, 0.8, 0.55])
    light /= np.linalg.norm(light)
    # Proper z-buffer rasteriser so overlapping parts (patches on the hide,
    # far legs behind the body) occlude correctly in the preview.
    pixels = np.array(img, dtype=np.uint8)
    zbuf = np.full((H, W), np.inf)
    for p in parts:
        for mat, verts, faces in p["prims"]:
            ns = normals(verts, faces)
            rel = verts - centre
            sx = W / 2 + rel @ right * scale
            sy = H / 2 - rel @ up * scale
            depth = rel @ forward  # smaller = nearer the camera
            base = np.array(MATERIALS[mat][0]) * 255
            for a, b, c in faces:
                n = np.mean(ns[[a, b, c]], axis=0)
                if np.dot(n, forward) > 0.02:
                    continue  # back face
                xs = np.array([sx[a], sx[b], sx[c]])
                ys = np.array([sy[a], sy[b], sy[c]])
                x0 = max(0, int(xs.min())); x1 = min(W - 1, int(xs.max()) + 1)
                y0 = max(0, int(ys.min())); y1 = min(H - 1, int(ys.max()) + 1)
                if x1 < x0 or y1 < y0:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
                den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
                if abs(den) < 1e-9:
                    continue
                w0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
                w1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
                w2 = 1 - w0 - w1
                inside = (w0 >= -0.01) & (w1 >= -0.01) & (w2 >= -0.01)
                if not inside.any():
                    continue
                d = w0 * depth[a] + w1 * depth[b] + w2 * depth[c]
                region = zbuf[y0:y1 + 1, x0:x1 + 1]
                hit = inside & (d < region)
                if not hit.any():
                    continue
                shade = 0.72 + 0.42 * max(0.0, float(np.dot(n, light)))
                col = np.clip(base * shade, 0, 255).astype(np.uint8)
                region[hit] = d[hit]
                pixels[y0:y1 + 1, x0:x1 + 1][hit] = col
    return Image.fromarray(pixels)


preview = Image.new("RGB", (1800, 640), (240, 244, 238))
preview.paste(render((-1, -0.06, 0)), (0, 0))          # side view, head right
preview.paste(render((-0.62, -0.30, -1)), (900, 0))    # 3/4 front view
preview.save(OUT_PNG)

all_verts = np.vstack([v for p in parts for _, v, _ in p["prims"]])
tri_count = sum(len(f) for p in parts for _, _, f in p["prims"])
print(f"parts={len(parts)} triangles={tri_count} glb_bytes={total}")
print("bounds_min", np.round(all_verts.min(axis=0), 3).tolist())
print("bounds_max", np.round(all_verts.max(axis=0), 3).tolist())
print(OUT_GLB)
print(OUT_PNG)
