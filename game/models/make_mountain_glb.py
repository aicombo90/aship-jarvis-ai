#!/usr/bin/env python3
"""Procedural mountain GLB for Pancad's open-world game.

Single landmark mountain, ~140 m footprint, 50 m peak, origin at ground
centre, Y up, base/apron at y=0. Vertex colours (COLOR_0) for
grass/forest/rock/snow, plus merged pine trees, boulders and a dirt path.
Deterministic seed. No textures.
"""
import json, math, struct
import numpy as np
from PIL import Image, ImageDraw

OUT_GLB = "mountain-model.glb"
OUT_PNG = "mountain-model-preview.png"
SEED = 20261231
rng = np.random.default_rng(SEED)

EXTENT = 80.0          # half-size of the square apron (160 x 160 m)
N = 161                # grid vertices per side
PEAK_H = 50.0

# ---------------------------------------------------------------- noise
_noise_grids = {}
def value_noise(x, z, cells):
    """Smooth value noise in [0,1]; x,z arrays in metres, cells = grid cells
    across the 160 m extent."""
    if cells not in _noise_grids:
        r = np.random.default_rng(SEED + cells * 7919)
        _noise_grids[cells] = r.random((cells, cells))
    g = _noise_grids[cells]
    u = ((x + EXTENT) / (2 * EXTENT) * cells) % cells
    v = ((z + EXTENT) / (2 * EXTENT) * cells) % cells
    iu = np.floor(u).astype(int) % cells
    iv = np.floor(v).astype(int) % cells
    fu = u - np.floor(u); fv = v - np.floor(v)
    fu = fu * fu * (3 - 2 * fu); fv = fv * fv * (3 - 2 * fv)
    iu1 = (iu + 1) % cells; iv1 = (iv + 1) % cells
    a = g[iv, iu]; b = g[iv, iu1]; c = g[iv1, iu]; d = g[iv1, iu1]
    return a + (b - a) * fu + (c - a) * fv + (a - b - c + d) * fu * fv

def ridged_fbm(x, z):
    total, amp, norm = 0.0, 1.0, 0.0
    for cells in (3, 6, 12, 24, 48):
        n = value_noise(x, z, cells)
        r = 1.0 - np.abs(2.0 * n - 1.0)
        total = total + amp * r * r
        norm += amp; amp *= 0.55
    return total / norm          # ~0..1, sharp crests

def fbm(x, z):
    total, amp, norm = 0.0, 1.0, 0.0
    for cells in (4, 8, 16, 32):
        total = total + amp * value_noise(x, z, cells)
        norm += amp; amp *= 0.5
    return total / norm

# ---------------------------------------------------------------- height
PEAKS = [  # x, z, height, sigma
    (-8.0, -6.0, 52.0, 36.0),    # main peak
    (36.0, 20.0, 29.0, 28.0),    # secondary ridge, front-right
    (-44.0, 28.0, 23.0, 25.0),   # shoulder, front-left
    (16.0, -42.0, 20.0, 23.0),   # back shoulder
    (-30.0, -34.0, 16.0, 21.0),  # back-left shoulder
]

def raw_height(x, z):
    base = np.zeros_like(np.asarray(x, float))
    for px, pz, h, s in PEAKS:
        d2 = (x - px) ** 2 + (z - pz) ** 2
        base = base + h * np.exp(-d2 / (2 * s * s))
    env = np.clip(base / 46.0, 0, 1)
    ridge = ridged_fbm(x, z)
    detail = fbm(x + 40.0, z - 25.0)
    h = base * (0.79 + 0.40 * ridge) + (detail - 0.5) * 2.6 * env
    # gentle foothill undulation outside the massif
    h = h + (fbm(x - 60.0, z + 55.0) - 0.5) * 2.2 * (1 - env)
    # apron: fade to flat ground at the square edge so it blends in
    r = np.maximum(np.abs(x), np.abs(z)) / EXTENT
    t = np.clip((1.0 - r) / 0.16, 0, 1)
    apron = t * t * (3 - 2 * t)
    return np.maximum(h, 0.0) * apron

# find scale so the peak is exactly PEAK_H
_xs = np.linspace(-EXTENT, EXTENT, N)
_gx, _gz = np.meshgrid(_xs, _xs)
_raw = raw_height(_gx, _gz)
RAW_MAX = float(_raw.max())

def height(x, z):
    # exponent > 1: broad foothills, peakier summit, peak exactly PEAK_H
    r = raw_height(np.asarray(x, float), np.asarray(z, float)) / RAW_MAX
    return PEAK_H * np.power(np.clip(r, 0, None), 1.28)

def slope_at(x, z, e=1.2):
    dx = (height(x + e, z) - height(x - e, z)) / (2 * e)
    dz = (height(x, z + e) - height(x, z - e)) / (2 * e)
    return math.hypot(float(dx), float(dz))

# ---------------------------------------------------------------- colours
def mix(a, b, t):
    t = np.clip(t, 0, 1)[..., None] if np.ndim(t) else t
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t

GRASS   = (0.30, 0.52, 0.20)
MEADOW  = (0.45, 0.60, 0.24)
FOREST  = (0.13, 0.34, 0.16)
DRY     = (0.48, 0.42, 0.24)
ROCK    = (0.42, 0.38, 0.35)
ROCK_D  = (0.30, 0.28, 0.27)
SNOW    = (0.96, 0.97, 0.99)

def terrain_colours(h, slope, x, z):
    var = fbm(x + 90.0, z + 90.0)                    # patchiness 0..1
    col = mix(GRASS, MEADOW, var)
    col = mix(col, FOREST, np.clip((h - 6) / 14, 0, 1) * (0.45 + 0.55 * var))
    col = mix(col, DRY, np.clip((h - 22) / 12, 0, 1) * 0.4)
    rock_t = np.clip((slope - 0.52) / 0.5, 0, 1)
    rock_t = np.maximum(rock_t, np.clip((h - 29) / 11, 0, 1) * 0.8)
    rock_t = rock_t * np.clip((h - 5) / 9, 0, 1)   # no rock on flat apron
    col = mix(col, mix(ROCK_D, ROCK, var), rock_t)
    snow_t = np.clip((h - 40.5 - (var - 0.5) * 3.0) / 3.5, 0, 1)
    snow_t *= np.clip(1.3 - slope * 0.8, 0.1, 1)  # less snow on cliffs
    col = mix(col, SNOW, snow_t)
    return np.clip(col, 0, 1)

# ---------------------------------------------------------------- path
def path_points(count=160):
    """Switchback dirt path up the front (+Z) side toward the main peak."""
    pts = []
    for i in range(count):
        t = i / (count - 1)
        radius = 90.0 + (15.0 - 90.0) * t
        ang = math.radians(66 - 42 * t) + math.sin(t * math.pi * 5.0) * 0.16 * (1 - t * 0.5)
        x = -8.0 + radius * math.sin(ang)
        z = -6.0 + radius * math.cos(ang)
        pts.append((x, z))
    return pts

PATH_PTS = path_points()

def dist_to_path(x, z):
    return min(math.hypot(x - px, z - pz) for px, pz in PATH_PTS[::4])

# ---------------------------------------------------------------- meshes
parts = []   # (name, material, verts, normals, colours, indices)

def smooth_normals(verts, faces):
    n = np.zeros_like(verts)
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    cr = np.cross(b - a, c - a)
    for k in range(3):
        np.add.at(n, faces[:, k], cr)
    ln = np.linalg.norm(n, axis=1); ln[ln == 0] = 1
    return n / ln[:, None]

# --- mountain heightfield
H = height(_gx, _gz)
gy, gx_ = np.gradient(H, _xs, _xs)
slope = np.hypot(gx_, gy)
verts = np.stack([_gx, H, _gz], axis=-1).reshape(-1, 3)
cols = terrain_colours(H, slope, _gx, _gz).reshape(-1, 3)
idx = np.arange(N * N).reshape(N, N)
a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
faces = np.concatenate([
    np.stack([a, c, b], -1).reshape(-1, 3),
    np.stack([b, c, d], -1).reshape(-1, 3)])
parts.append(("Mountain", "MountainVertexColour", verts,
              smooth_normals(verts, faces), cols, faces.reshape(-1)))

# --- flat-shaded triangle soup helper (trees / boulders / path)
class Soup:
    def __init__(self):
        self.v, self.c = [], []
    def tri(self, p1, p2, p3, colour):
        self.v += [p1, p2, p3]
        self.c += [colour] * 3
    def quad(self, p1, p2, p3, p4, colour):
        self.tri(p1, p2, p3, colour); self.tri(p1, p3, p4, colour)
    def cone(self, cx, cy, cz, r, h, colour, seg=7, phase=0.0):
        apex = (cx, cy + h, cz)
        ring = [(cx + r * math.cos(phase + 2 * math.pi * i / seg), cy,
                 cz + r * math.sin(phase + 2 * math.pi * i / seg)) for i in range(seg)]
        for i in range(seg):
            self.tri(ring[i], ring[(i + 1) % seg], apex, colour)
    def cylinder(self, cx, cy, cz, r, h, colour, seg=5):
        bot = [(cx + r * math.cos(2 * math.pi * i / seg), cy,
                cz + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        top = [(x, cy + h, z) for x, _, z in bot]
        for i in range(seg):
            self.quad(bot[i], bot[(i + 1) % seg], top[(i + 1) % seg], top[i], colour)
    def finish(self, name, material):
        v = np.array(self.v, float)
        f = np.arange(len(v)).reshape(-1, 3)
        cr = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        ln = np.linalg.norm(cr, axis=1); ln[ln == 0] = 1
        n = np.repeat(cr / ln[:, None], 3, axis=0)
        parts.append((name, material, v, n, np.array(self.c, float),
                      np.arange(len(v))))

# --- pine trees on lower / mid slopes
trees = Soup()
placed, tries = 0, 0
while placed < 380 and tries < 20000:
    tries += 1
    x, z = rng.uniform(-72, 72, 2)
    h = float(height(x, z))
    if not (2.5 < h < 25.0):
        continue
    if slope_at(x, z) > 0.62 or dist_to_path(x, z) < 4.0:
        continue
    if float(fbm(np.array(x + 30.0), np.array(z - 30.0))) < 0.38:
        continue                                    # clump into woods
    s = rng.uniform(0.8, 1.5)                       # tree scale
    y = h - 0.25                                    # sink trunk base in
    trunk = (0.32, 0.21, 0.12)
    g = rng.uniform(0.75, 1.15)
    leaf = (0.10 * g, 0.32 * g, 0.14 * g)
    leaf2 = (0.13 * g, 0.38 * g, 0.16 * g)
    trees.cylinder(x, y, z, 0.16 * s, 1.5 * s, trunk)
    ph = rng.uniform(0, 6.28)
    trees.cone(x, y + 1.1 * s, z, 1.55 * s, 2.6 * s, leaf, 7, ph)
    trees.cone(x, y + 2.5 * s, z, 1.15 * s, 2.3 * s, leaf2, 7, ph + 0.4)
    trees.cone(x, y + 3.8 * s, z, 0.72 * s, 1.9 * s, leaf, 7, ph + 0.8)
    placed += 1
trees.finish("PineTrees", "PineTrees")
print("trees placed:", placed)

# --- boulders
boulders = Soup()
placed, tries = 0, 0
while placed < 110 and tries < 8000:
    tries += 1
    x, z = rng.uniform(-74, 74, 2)
    h = float(height(x, z))
    if h > 34.0 or dist_to_path(x, z) < 3.0:
        continue
    r = rng.uniform(0.7, 2.6)
    grey = rng.uniform(0.34, 0.55)
    col = (grey, grey * 0.97, grey * 0.92)
    cy = h + r * 0.25                               # half-buried
    seg, rings = 7, 4
    ph = rng.uniform(0, 6.28)
    squash = rng.uniform(0.55, 0.8)
    ring_pts = []
    for j in range(rings + 1):
        theta = math.pi * j / rings
        ring = []
        for i in range(seg):
            phi = ph + 2 * math.pi * i / seg
            wob = 1.0 + 0.22 * math.sin(phi * 3 + j * 1.7 + ph)
            ring.append((x + r * wob * math.sin(theta) * math.cos(phi),
                         max(0.02, cy + r * squash * math.cos(theta)),
                         z + r * wob * math.sin(theta) * math.sin(phi)))
        ring_pts.append(ring)
    for j in range(rings):
        for i in range(seg):
            boulders.quad(ring_pts[j][i], ring_pts[j][(i + 1) % seg],
                          ring_pts[j + 1][(i + 1) % seg], ring_pts[j + 1][i], col)
    placed += 1
boulders.finish("Boulders", "Boulders")
print("boulders placed:", placed)

# --- dirt path ribbon
path = Soup()
half_w = 1.25
prev = None
for i, (x, z) in enumerate(PATH_PTS):
    x2, z2 = PATH_PTS[min(i + 1, len(PATH_PTS) - 1)]
    x1, z1 = PATH_PTS[max(i - 1, 0)]
    dx, dz = x2 - x1, z2 - z1
    ln = math.hypot(dx, dz) or 1.0
    px, pz = -dz / ln * half_w, dx / ln * half_w
    lx, lz, rx, rz = x + px, z + pz, x - px, z - pz
    shade = 0.92 + 0.08 * math.sin(i * 1.3)
    col = (0.72 * shade, 0.60 * shade, 0.42 * shade)
    cur = ((lx, float(height(lx, lz)) + 0.22, lz),
           (rx, float(height(rx, rz)) + 0.22, rz), col)
    if prev is not None:
        path.quad(prev[0], prev[1], cur[1], cur[0], col)
    prev = cur
path.finish("DirtPath", "DirtPath")

# ---------------------------------------------------------------- GLB write
MATERIALS = {
    "MountainVertexColour": 1.0,
    "PineTrees": 0.95,
    "Boulders": 1.0,
    "DirtPath": 1.0,
}
mat_names = list(MATERIALS)
gltf = {
    "asset": {"version": "2.0", "generator": "Rohit procedural mountain builder"},
    "scene": 0,
    "scenes": [{"name": "Mountain", "nodes": list(range(len(parts)))}],
    "nodes": [], "meshes": [], "materials": [], "accessors": [],
    "bufferViews": [], "buffers": [{"byteLength": 0}],
}
for name in mat_names:
    gltf["materials"].append({
        "name": name,
        "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1],
                                 "metallicFactor": 0.0,
                                 "roughnessFactor": MATERIALS[name]},
    })

binary = bytearray()
def add_buffer(data, target):
    while len(binary) % 4:
        binary.append(0)
    off = len(binary); binary.extend(data)
    gltf["bufferViews"].append({"buffer": 0, "byteOffset": off,
                                 "byteLength": len(data), "target": target})
    return len(gltf["bufferViews"]) - 1

for idx, (name, mat, verts, norms, cols, indices) in enumerate(parts):
    rgba = np.concatenate([cols, np.ones((len(cols), 1))], axis=1)
    pv = add_buffer(verts.astype('<f4').tobytes(), 34962)
    nv = add_buffer(norms.astype('<f4').tobytes(), 34962)
    cv = add_buffer(rgba.astype('<f4').tobytes(), 34962)
    iv = add_buffer(indices.astype('<u4').tobytes(), 34963)
    pa = len(gltf["accessors"])
    gltf["accessors"].append({"bufferView": pv, "componentType": 5126,
        "count": len(verts), "type": "VEC3",
        "min": verts.min(axis=0).tolist(), "max": verts.max(axis=0).tolist()})
    gltf["accessors"].append({"bufferView": nv, "componentType": 5126,
        "count": len(verts), "type": "VEC3"})
    gltf["accessors"].append({"bufferView": cv, "componentType": 5126,
        "count": len(verts), "type": "VEC4"})
    gltf["accessors"].append({"bufferView": iv, "componentType": 5125,
        "count": len(indices), "type": "SCALAR"})
    gltf["meshes"].append({"name": name, "primitives": [{
        "attributes": {"POSITION": pa, "NORMAL": pa + 1, "COLOR_0": pa + 2},
        "indices": pa + 3, "material": mat_names.index(mat), "mode": 4}]})
    gltf["nodes"].append({"name": name, "mesh": idx})

gltf["buffers"][0]["byteLength"] = len(binary)
json_bytes = json.dumps(gltf, separators=(',', ':')).encode()
json_bytes += b' ' * ((4 - len(json_bytes) % 4) % 4)
bin_bytes = bytes(binary); bin_bytes += b'\x00' * ((4 - len(bin_bytes) % 4) % 4)
total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
with open(OUT_GLB, 'wb') as f:
    f.write(struct.pack('<III', 0x46546C67, 2, total))
    f.write(struct.pack('<II', len(json_bytes), 0x4E4F534A)); f.write(json_bytes)
    f.write(struct.pack('<II', len(bin_bytes), 0x004E4942)); f.write(bin_bytes)

# ---------------------------------------------------------------- preview
def render(azimuth_deg, elevation_deg, W=920, Hh=680):
    img = Image.new('RGB', (W, Hh), (226, 236, 244))
    draw = ImageDraw.Draw(img)
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    # camera basis: forward (into screen), right, up
    fwd = np.array([-math.sin(az) * math.cos(el), -math.sin(el),
                    -math.cos(az) * math.cos(el)])
    right = np.array([math.cos(az), 0, -math.sin(az)])
    up = np.cross(right, fwd)
    light = np.array([0.45, 0.8, 0.4]); light /= np.linalg.norm(light)
    scale = W / 232.0
    tris = []
    for name, mat, verts, norms, cols, indices in parts:
        faces = indices.reshape(-1, 3)
        for f in faces:
            p = verts[f]
            depth = float(np.mean(p @ fwd))
            sx = W / 2 + (p @ right) * scale
            sy = Hh * 0.84 - (p @ up) * scale
            n = np.mean(norms[f], axis=0)
            shade = 0.55 + 0.45 * max(0.0, float(n @ light))
            base = np.mean(cols[f], axis=0) * 255
            col = tuple(np.clip(base * shade, 0, 255).astype(int))
            tris.append((depth, list(zip(sx, sy)), col))
    for _, pts, col in sorted(tris, key=lambda t: -t[0]):
        draw.polygon(pts, fill=col)
    return img

preview = Image.new('RGB', (1840, 680), (226, 236, 244))
preview.paste(render(35, 24), (0, 0))       # front-right 3/4 (path side)
preview.paste(render(215, 24), (920, 0))    # back-left 3/4
preview.crop((0, 165, 1840, 680)).save(OUT_PNG)

tri_count = sum(len(p[5]) // 3 for p in parts)
all_v = np.concatenate([p[2] for p in parts])
print(f"parts={len(parts)} triangles={tri_count} glb_bytes={total}")
print("bounds min", all_v.min(axis=0).round(2), "max", all_v.max(axis=0).round(2))
print(OUT_GLB); print(OUT_PNG)
