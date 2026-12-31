import json, math, struct
import numpy as np
from PIL import Image, ImageDraw

OUT_GLB = "car-model.glb"
OUT_PNG = "car-model-preview.png"

# name -> (srgb rgb, metallic, roughness, alpha, emissive rgb or None)
MATERIALS = {
    "paint_red":    ((0.60, 0.040, 0.055), 0.55, 0.26, 1.0, None),
    "paint_dark":   ((0.42, 0.028, 0.040), 0.55, 0.32, 1.0, None),
    "black_trim":   ((0.045, 0.045, 0.050), 0.10, 0.62, 1.0, None),
    "glass":        ((0.070, 0.130, 0.170), 0.10, 0.06, 0.55, None),
    "mirror_glass": ((0.65, 0.75, 0.82), 1.00, 0.08, 1.0, None),
    "chrome":       ((0.85, 0.87, 0.90), 1.00, 0.16, 1.0, None),
    "silver_wheel": ((0.62, 0.64, 0.67), 0.90, 0.34, 1.0, None),
    "wheel_dark":   ((0.16, 0.16, 0.18), 0.60, 0.45, 1.0, None),
    "tyre":         ((0.028, 0.028, 0.030), 0.00, 0.95, 1.0, None),
    "headlight":    ((0.82, 0.90, 1.00), 0.20, 0.12, 1.0, (0.35, 0.42, 0.50)),
    "taillight":    ((0.68, 0.030, 0.045), 0.20, 0.18, 1.0, (0.45, 0.02, 0.03)),
    "indicator":    ((0.95, 0.52, 0.06), 0.10, 0.25, 1.0, (0.40, 0.18, 0.01)),
    "plate_white":  ((0.93, 0.93, 0.91), 0.00, 0.45, 1.0, None),
    "interior":     ((0.10, 0.10, 0.115), 0.00, 0.85, 1.0, None),
    "seat_fabric":  ((0.16, 0.20, 0.28), 0.00, 0.92, 1.0, None),
    "skid_plate":   ((0.55, 0.57, 0.60), 0.85, 0.40, 1.0, None),
}

parts = []          # name, material, verts, faces, parent (wheel name or None)
wheel_centers = {}  # name -> translation

def rot_matrix(rx=0, ry=0, rz=0):
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]], float)
    Ry = np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]], float)
    Rz = np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]], float)
    return Rz @ Ry @ Rx

class Geo:
    def __init__(self):
        self.v = []
        self.f = []
    def add(self, verts, faces):
        verts = [np.asarray(x, float) for x in verts]
        faces = [tuple(x) for x in faces]
        if faces:
            c = np.mean(verts, axis=0)
            vol = 0.0
            for a,b,d in faces:
                vol += np.dot(verts[a]-c, np.cross(verts[b]-c, verts[d]-c))
            if vol < 0:
                faces = [(a,d,b) for a,b,d in faces]
        off = len(self.v)
        self.v.extend(verts)
        self.f.extend([(a+off,b+off,d+off) for a,b,d in faces])
        return self
    def ellipsoid(self, center, radii, rot=(0,0,0), lat=18, lon=24, power=1.0):
        center = np.asarray(center,float); radii=np.asarray(radii,float); R=rot_matrix(*rot)
        verts=[]
        for i in range(lat+1):
            theta = math.pi*i/lat
            for j in range(lon):
                phi = 2*math.pi*j/lon
                u = np.array([math.sin(theta)*math.cos(phi), math.cos(theta), math.sin(theta)*math.sin(phi)])
                if power != 1.0:
                    u = np.sign(u)*(np.abs(u)**power)
                verts.append(center + R@(u*radii))
        faces=[]
        for i in range(lat):
            for j in range(lon):
                a=i*lon+j; b=i*lon+(j+1)%lon; c=(i+1)*lon+j; d=(i+1)*lon+(j+1)%lon
                faces.append((a,c,b)); faces.append((b,c,d))
        return self.add(verts,faces)
    def rounded_box(self, center, size, rot=(0,0,0), lat=16, lon=22):
        return self.ellipsoid(center, np.asarray(size,float)/2, rot=rot, lat=lat, lon=lon, power=0.60)
    def box(self, center, size, rot=(0,0,0)):
        center=np.asarray(center,float); hx,hy,hz=np.asarray(size,float)/2; R=rot_matrix(*rot)
        corners=[center+R@np.array([sx*hx,sy*hy,sz*hz]) for sx in(-1,1) for sy in(-1,1) for sz in(-1,1)]
        # index bits: x*4? built as sx outer: 0:--- 1:--+ 2:-+- 3:-++ 4:+-- 5:+-+ 6:++- 7:+++
        quads=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
        faces=[]
        for a,b,c,d in quads:
            faces.append((a,b,c)); faces.append((a,c,d))
        return self.add(corners,faces)
    def tube(self, p1, p2, r1, r2=None, seg=14, cap=True):
        if r2 is None: r2=r1
        p1=np.asarray(p1,float); p2=np.asarray(p2,float)
        axis=p2-p1; axis=axis/np.linalg.norm(axis)
        helper=np.array([0,0,1.0]) if abs(axis[2])<0.9 else np.array([1.0,0,0])
        u=np.cross(axis,helper); u/=np.linalg.norm(u)
        v=np.cross(axis,u)
        verts=[]
        for p,r in [(p1,r1),(p2,r2)]:
            for j in range(seg):
                a=2*math.pi*j/seg
                verts.append(p+(u*math.cos(a)+v*math.sin(a))*r)
        faces=[]
        for j in range(seg):
            a=j; b=(j+1)%seg; c=seg+j; d=seg+(j+1)%seg
            faces.append((a,b,c)); faces.append((b,d,c))
        self.add(verts,faces)
        if cap:
            for p,r in [(p1,r1),(p2,r2)]:
                self.ellipsoid(p,(r,r,r),lat=10,lon=seg)
        return self
    def cylinder(self, p1, p2, r, seg=20):
        p1=np.asarray(p1,float); p2=np.asarray(p2,float)
        axis=p2-p1; axis=axis/np.linalg.norm(axis)
        helper=np.array([0,0,1.0]) if abs(axis[2])<0.9 else np.array([1.0,0,0])
        u=np.cross(axis,helper); u/=np.linalg.norm(u)
        v=np.cross(axis,u)
        verts=[]
        for p in (p1,p2):
            for j in range(seg):
                a=2*math.pi*j/seg
                verts.append(p+(u*math.cos(a)+v*math.sin(a))*r)
        c1=len(verts); verts.append(p1)
        c2=len(verts); verts.append(p2)
        faces=[]
        for j in range(seg):
            a=j; b=(j+1)%seg; c=seg+j; d=seg+(j+1)%seg
            faces.append((a,b,c)); faces.append((b,d,c))
            faces.append((c1,b,a)); faces.append((c2,c,d))
        return self.add(verts,faces)
    def torus(self, center, axis, R, r, seg=36, tseg=12, arc=None):
        center=np.asarray(center,float); axis=np.asarray(axis,float); axis/=np.linalg.norm(axis)
        helper=np.array([0,0,1.0]) if abs(axis[2])<0.9 else np.array([1.0,0,0])
        u=np.cross(axis,helper); u/=np.linalg.norm(u)
        v=np.cross(axis,u)
        verts=[]
        a0,a1 = arc if arc else (0,2*math.pi)
        for i in range(seg+1 if arc else seg):
            a=a0+(a1-a0)*i/seg
            ring_c=center+(u*math.cos(a)+v*math.sin(a))*R
            radial=u*math.cos(a)+v*math.sin(a)
            for j in range(tseg):
                b=2*math.pi*j/tseg
                verts.append(ring_c+(radial*math.cos(b)+axis*math.sin(b))*r)
        faces=[]
        rows=seg+1 if arc else seg
        for i in range(seg):
            for j in range(tseg):
                a=i*tseg+j; b=((i+1)%rows)*tseg+j
                c=i*tseg+(j+1)%tseg; d=((i+1)%rows)*tseg+(j+1)%tseg
                faces.append((a,b,c)); faces.append((b,d,c))
        return self.add(verts,faces)
    def loft(self, sections, seg=44, power=0.55):
        # sections: (z, halfwidth, y_bottom, y_top)
        verts=[]
        for z,w,yb,yt in sections:
            cy=(yb+yt)/2; ry=(yt-yb)/2
            for j in range(seg):
                a=2*math.pi*j/seg
                ca,sa=math.cos(a),math.sin(a)
                x=np.sign(ca)*(abs(ca)**power)*w
                y=cy+np.sign(sa)*(abs(sa)**power)*ry
                if sa<0: x*=0.93          # tuck the underside in
                verts.append([x,y,z])
        faces=[]
        for i in range(len(sections)-1):
            for j in range(seg):
                a=i*seg+j; b=i*seg+(j+1)%seg; c=(i+1)*seg+j; d=(i+1)*seg+(j+1)%seg
                faces.append((a,b,c)); faces.append((b,d,c))
        for si in (0,len(sections)-1):
            z,w,yb,yt=sections[si]
            ci=len(verts); verts.append([0,(yb+yt)/2,z])
            base=si*seg
            for j in range(seg):
                if si==0: faces.append((ci,base+(j+1)%seg,base+j))
                else: faces.append((ci,base+j,base+(j+1)%seg))
        return self.add(verts,faces)
    def lathe_x(self, profile, seg=40):
        # profile: (x, radius), revolved around X axis
        verts=[]
        for x,r in profile:
            for j in range(seg):
                a=2*math.pi*j/seg
                verts.append([x, r*math.cos(a), r*math.sin(a)])
        faces=[]
        for i in range(len(profile)-1):
            for j in range(seg):
                a=i*seg+j; b=i*seg+(j+1)%seg; c=(i+1)*seg+j; d=(i+1)*seg+(j+1)%seg
                faces.append((a,b,c)); faces.append((b,d,c))
        return self.add(verts,faces)

def part(name, material, geo, parent=None):
    parts.append((name, material, np.array(geo.v,float), geo.f, parent))

# ---------------- Body shell (front = +Z) ----------------
g=Geo(); g.loft([
    (-2.00,0.76,0.40,0.90),(-1.96,0.83,0.31,0.97),(-1.72,0.855,0.26,1.00),
    (-1.28,0.860,0.25,1.02),(-0.60,0.855,0.25,1.03),(0.20,0.850,0.25,1.02),
    (0.80,0.845,0.25,0.99),(1.28,0.855,0.25,0.95),(1.70,0.840,0.27,0.90),
    (1.94,0.805,0.32,0.84),(2.00,0.74,0.40,0.79)], seg=48)
part("Body","paint_red",g)

# ---------------- Cabin glass + roof ----------------
g=Geo(); g.loft([
    (0.84,0.72,0.94,1.01),(0.58,0.755,0.94,1.31),(0.30,0.740,0.94,1.480),
    (-0.10,0.730,0.94,1.500),(-0.70,0.725,0.94,1.500),(-1.05,0.720,0.94,1.485),
    (-1.45,0.735,0.94,1.27),(-1.78,0.755,0.94,1.00)], seg=44)
part("Cabin_Glass","glass",g)

g=Geo(); g.loft([
    (0.34,0.700,1.485,1.535),(0.05,0.715,1.505,1.555),(-0.55,0.710,1.505,1.555),
    (-0.95,0.700,1.490,1.540),(-1.10,0.685,1.465,1.510)], seg=40)
part("Roof","paint_red",g)

# A-pillars, B/C pillars
for side,s in [("L",1),("R",-1)]:
    g=Geo(); g.tube((s*0.735,0.98,0.80),(s*0.705,1.50,0.30),0.035,0.030,seg=12)
    part(f"A_Pillar_{side}","paint_red",g)
    g=Geo(); g.box((s*0.738,1.24,-0.38),(0.035,0.60,0.075))
    part(f"B_Pillar_{side}","black_trim",g)
    g=Geo(); g.tube((s*0.720,1.50,-1.06),(s*0.752,0.99,-1.72),0.040,0.045,seg=12)
    part(f"C_Pillar_{side}","paint_red",g)
    # roof rails + feet
    g=Geo(); g.tube((s*0.54,1.582,0.18),(s*0.54,1.582,-0.92),0.018,seg=12)
    for z in (0.14,-0.88):
        g.tube((s*0.54,1.540,z),(s*0.54,1.582,z),0.014,seg=10)
    part(f"Roof_Rail_{side}","black_trim",g)

# Rear spoiler
g=Geo(); g.rounded_box((0,1.528,-1.14),(1.14,0.038,0.22),rot=(-0.14,0,0))
part("Rear_Spoiler","paint_dark",g)

# ---------------- Interior (seen through glass) ----------------
g=Geo(); g.rounded_box((0,1.00,0.52),(1.34,0.20,0.36),rot=(0.12,0,0))
part("Dashboard","interior",g)
g=Geo(); g.box((0,0.86,0.08),(0.30,0.30,0.75))
part("Centre_Console","interior",g)
# steering wheel, right-hand drive (car's right = -X when front is +Z)
g=Geo(); g.torus((-0.36,1.10,0.34),(0,0.42,1),0.185,0.022,seg=32,tseg=10)
g.tube((-0.36,1.10,0.34),(-0.36,1.02,0.50),0.028,seg=12)
g.box((-0.36,1.10,0.345),(0.30,0.045,0.03),rot=(-0.40,0,0))
part("Steering_Wheel","interior",g)
for side,s in [("L",1),("R",-1)]:
    g=Geo()
    g.rounded_box((s*0.36,0.74,-0.02),(0.54,0.14,0.55))
    g.rounded_box((s*0.36,1.06,-0.30),(0.54,0.62,0.15),rot=(-0.16,0,0))
    g.rounded_box((s*0.36,1.42,-0.37),(0.30,0.16,0.11),rot=(-0.16,0,0))
    part(f"Front_Seat_{side}","seat_fabric",g)
g=Geo()
g.rounded_box((0,0.74,-0.92),(1.28,0.14,0.50))
g.rounded_box((0,1.05,-1.16),(1.28,0.60,0.15),rot=(-0.14,0,0))
for x in (-0.42,0,0.42):
    g.rounded_box((x,1.40,-1.22),(0.28,0.15,0.11),rot=(-0.14,0,0))
part("Rear_Seat","seat_fabric",g)

# ---------------- Front / rear details ----------------
g=Geo(); g.rounded_box((0,0.70,1.945),(1.02,0.25,0.08),rot=(0.10,0,0))
part("Grille","black_trim",g)
g=Geo()
for i,y in enumerate((0.625,0.70,0.775)):
    g.box((0,y,1.992),(0.92,0.028,0.016),rot=(0.10,0,0))
part("Grille_Chrome_Slats","chrome",g)

for side,s in [("L",1),("R",-1)]:
    g=Geo(); g.rounded_box((s*0.585,0.780,1.915),(0.42,0.130,0.075),rot=(0.08,-s*0.22,0))
    part(f"Headlight_{side}","headlight",g)
    g=Geo()
    g.cylinder((s*0.50,0.785,1.945),(s*0.50,0.785,1.965),0.048,seg=18)
    g.cylinder((s*0.655,0.780,1.925),(s*0.655,0.780,1.945),0.036,seg=16)
    part(f"Headlight_Lenses_{side}","chrome",g)
    g=Geo(); g.box((s*0.585,0.690,1.955),(0.40,0.035,0.025),rot=(0,-s*0.22,0))
    part(f"Front_Indicator_{side}","indicator",g)
    g=Geo(); g.rounded_box((s*0.575,0.905,-1.940),(0.44,0.145,0.075),rot=(-0.06,s*0.20,0))
    part(f"Taillight_{side}","taillight",g)
    g=Geo(); g.box((s*0.575,0.805,-1.965),(0.40,0.035,0.025),rot=(0,s*0.20,0))
    part(f"Rear_Indicator_{side}","indicator",g)
    g=Geo(); g.cylinder((s*0.62,0.40,1.965),(s*0.62,0.40,1.99),0.052,seg=18)
    part(f"Fog_Lamp_{side}","headlight",g)
    g=Geo(); g.box((s*0.62,0.40,-1.985),(0.16,0.045,0.022))
    part(f"Rear_Reflector_{side}","taillight",g)

g=Geo(); g.rounded_box((0,0.42,1.905),(1.66,0.36,0.18))
part("Front_Bumper","paint_red",g)
g=Geo(); g.rounded_box((0,0.265,1.96),(1.30,0.13,0.14))
part("Front_Lower_Valance","black_trim",g)
g=Geo(); g.box((0,0.205,1.99),(0.85,0.05,0.06),rot=(0.25,0,0))
part("Front_Skid_Plate","skid_plate",g)
g=Geo(); g.rounded_box((0,0.44,-1.915),(1.66,0.38,0.18))
part("Rear_Bumper","paint_red",g)
g=Geo(); g.rounded_box((0,0.27,-1.97),(1.34,0.14,0.14))
part("Rear_Lower_Valance","black_trim",g)
g=Geo(); g.box((0,0.215,-2.00),(0.85,0.05,0.06),rot=(-0.25,0,0))
part("Rear_Skid_Plate","skid_plate",g)

g=Geo(); g.box((0,0.545,2.020),(0.52,0.135,0.016))
part("Number_Plate_Front","plate_white",g)
g=Geo(); g.box((0,0.62,-2.020),(0.52,0.135,0.016))
part("Number_Plate_Rear","plate_white",g)

g=Geo(); g.cylinder((-0.55,0.22,-1.95),(-0.55,0.22,-2.035),0.038,seg=16)
part("Exhaust","chrome",g)
g=Geo(); g.cylinder((-0.55,0.22,-2.030),(-0.55,0.22,-2.040),0.028,seg=16)
part("Exhaust_Opening","black_trim",g)

# ---------------- Side details ----------------
for side,s in [("L",1),("R",-1)]:
    # mirrors
    g=Geo(); g.tube((s*0.80,1.06,0.66),(s*0.885,1.12,0.64),0.020,seg=10)
    part(f"Mirror_Stalk_{side}","black_trim",g)
    g=Geo(); g.rounded_box((s*0.905,1.14,0.63),(0.13,0.115,0.075))
    part(f"Mirror_Housing_{side}","paint_red",g)
    g=Geo(); g.box((s*0.905,1.14,0.590),(0.11,0.095,0.012))
    part(f"Mirror_Glass_{side}","mirror_glass",g)
    # door outlines (thin dark lines just off the body side)
    g=Geo()
    for z0,z1 in [(0.58,-0.34),(-0.40,-1.14)]:
        x=s*0.862
        pts=[(x,0.46,z0),(x,0.99,z0),(x,0.99,z1),(x,0.46,z1),(x,0.46,z0)]
        for a,b in zip(pts,pts[1:]):
            g.tube(a,b,0.0075,seg=8,cap=False)
    part(f"Door_Outlines_{side}","black_trim",g)
    # handles + side trim + sill cladding
    g=Geo()
    for z in (-0.20,-0.98):
        g.rounded_box((s*0.868,0.925,z),(0.028,0.035,0.17),lat=10,lon=14)
    part(f"Door_Handles_{side}","chrome",g)
    g=Geo(); g.rounded_box((s*0.858,0.40,-0.28),(0.035,0.10,1.72),lat=12,lon=18)
    part(f"Side_Cladding_{side}","black_trim",g)
    g=Geo(); g.box((s*0.866,0.62,-0.28),(0.018,0.030,1.66))
    part(f"Side_Trim_Chrome_{side}","chrome",g)
    # wheel-arch trim + dark wheel well
    for pos,z in [("F",1.28),("R",-1.28)]:
        g=Geo(); g.torus((s*0.862,0.33,z),(1,0,0),0.375,0.036,seg=30,tseg=10,arc=(math.pi-1.30,math.pi+1.30))
        part(f"Wheel_Arch_{pos}{side}","black_trim",g)
        g=Geo(); g.cylinder((s*0.845,0.375,z),(s*0.862,0.375,z),0.370,seg=36)
        part(f"Wheel_Well_{pos}{side}","black_trim",g)

# ---------------- Wheels (separate nodes, local origin at hub) ----------------
def build_wheel(name, center, s):
    wheel_centers[name] = center
    # tyre with rounded shoulders
    g=Geo(); g.lathe_x([(-0.105,0.245),(-0.120,0.288),(-0.105,0.316),(-0.05,0.326),
                        (0.05,0.326),(0.105,0.316),(0.120,0.288),(0.105,0.245)], seg=44)
    part(name+"_Tyre","tyre",g,parent=name)
    # tread grooves
    g=Geo()
    for xo in (-0.055,0.0,0.055):
        g.torus((xo,0,0),(1,0,0),0.325,0.005,seg=44,tseg=6)
    part(name+"_Tread","black_trim",g,parent=name)
    # rim barrel + face
    g=Geo(); g.cylinder((-0.10,0,0),(0.10,0,0),0.208,seg=36)
    part(name+"_Rim","wheel_dark",g,parent=name)
    g=Geo(); g.cylinder((s*0.085,0,0),(s*0.115,0,0),0.200,seg=36)
    part(name+"_Rim_Face","wheel_dark",g,parent=name)
    # 5 twin spokes
    g=Geo()
    for k in range(5):
        a=2*math.pi*k/5
        for da in (-0.14,0.14):
            ang=a+da
            cy,cz=math.cos(ang)*0.115,math.sin(ang)*0.115
            g.box((s*0.118,cy,cz),(0.030,0.185,0.052),rot=(ang,0,0))
    part(name+"_Spokes","silver_wheel",g,parent=name)
    g=Geo(); g.cylinder((s*0.10,0,0),(s*0.135,0,0),0.052,seg=20)
    part(name+"_Hub","wheel_dark",g,parent=name)
    g=Geo()
    for k in range(5):
        a=2*math.pi*k/5+0.3
        g.cylinder((s*0.125,math.cos(a)*0.032,math.sin(a)*0.032),
                   (s*0.140,math.cos(a)*0.032,math.sin(a)*0.032),0.009,seg=8)
    part(name+"_Lug_Nuts","chrome",g,parent=name)

build_wheel("Wheel_FL",( 0.745,0.33, 1.28), 1)
build_wheel("Wheel_FR",(-0.745,0.33, 1.28),-1)
build_wheel("Wheel_RL",( 0.745,0.33,-1.28), 1)
build_wheel("Wheel_RR",(-0.745,0.33,-1.28),-1)

# ---------------- GLB writing ----------------
def normals(verts, faces):
    n=np.zeros_like(verts)
    for a,b,c in faces:
        cr=np.cross(verts[b]-verts[a], verts[c]-verts[a])
        n[a]+=cr; n[b]+=cr; n[c]+=cr
    ln=np.linalg.norm(n,axis=1); ln[ln==0]=1
    return n/ln[:,None]

def srgb_to_linear(c):
    return tuple((x/12.92 if x<=0.04045 else ((x+0.055)/1.055)**2.4) for x in c)

material_names=list(MATERIALS.keys())
gltf={
    "asset":{"version":"2.0","generator":"Rohit procedural car builder"},
    "scene":0,
    "scenes":[{"name":"Hatchback Car","nodes":[0]}],
    "nodes":[], "meshes":[], "materials":[], "accessors":[], "bufferViews":[],
    "buffers":[{"byteLength":0}],
}
for name in material_names:
    rgb,metal,rough,alpha,emis=MATERIALS[name]
    mat={
        "name":name,
        "pbrMetallicRoughness":{"baseColorFactor":[*srgb_to_linear(rgb),alpha],
                                "metallicFactor":metal,"roughnessFactor":rough},
    }
    if alpha<1.0:
        mat["alphaMode"]="BLEND"
    if emis:
        mat["emissiveFactor"]=list(srgb_to_linear(emis))
    gltf["materials"].append(mat)

binary=bytearray()
def add_buffer(data, target=None):
    while len(binary)%4: binary.append(0)
    off=len(binary); binary.extend(data)
    view={"buffer":0,"byteOffset":off,"byteLength":len(data)}
    if target: view["target"]=target
    gltf["bufferViews"].append(view)
    return len(gltf["bufferViews"])-1

# node 0 = Car root; then one node per part; then wheel group nodes
wheel_node_index={}
part_node_index=[]
for idx,(name,mat,verts,faces,parent) in enumerate(parts):
    verts32=verts.astype('<f4'); norms=normals(verts,faces).astype('<f4')
    idxs=np.array(faces,dtype='<u4').reshape(-1)
    pv=add_buffer(verts32.tobytes(),34962)
    nv=add_buffer(norms.tobytes(),34962)
    iv=add_buffer(idxs.tobytes(),34963)
    pa=len(gltf["accessors"])
    gltf["accessors"].append({"bufferView":pv,"componentType":5126,"count":len(verts),
        "type":"VEC3","min":verts.min(axis=0).tolist(),"max":verts.max(axis=0).tolist()})
    gltf["accessors"].append({"bufferView":nv,"componentType":5126,"count":len(verts),"type":"VEC3"})
    gltf["accessors"].append({"bufferView":iv,"componentType":5125,"count":len(idxs),"type":"SCALAR"})
    gltf["meshes"].append({"name":name,"primitives":[{
        "attributes":{"POSITION":pa,"NORMAL":pa+1},"indices":pa+2,
        "material":material_names.index(mat),"mode":4}]})

gltf["nodes"].append({"name":"Car","children":[]})   # index 0
for idx,(name,mat,verts,faces,parent) in enumerate(parts):
    part_node_index.append(len(gltf["nodes"]))
    gltf["nodes"].append({"name":name,"mesh":idx})
for wname,center in wheel_centers.items():
    wheel_node_index[wname]=len(gltf["nodes"])
    gltf["nodes"].append({"name":wname,"translation":list(center),"children":[]})
for idx,(name,mat,verts,faces,parent) in enumerate(parts):
    node_i=part_node_index[idx]
    if parent:
        gltf["nodes"][wheel_node_index[parent]]["children"].append(node_i)
    else:
        gltf["nodes"][0]["children"].append(node_i)
for wname in wheel_centers:
    gltf["nodes"][0]["children"].append(wheel_node_index[wname])

gltf["buffers"][0]["byteLength"]=len(binary)
json_bytes=json.dumps(gltf,separators=(',',':')).encode()
json_bytes += b' '*((4-len(json_bytes)%4)%4)
bin_bytes=bytes(binary); bin_bytes += b'\x00'*((4-len(bin_bytes)%4)%4)
total=12+8+len(json_bytes)+8+len(bin_bytes)
with open(OUT_GLB,'wb') as f:
    f.write(struct.pack('<III',0x46546C67,2,total))
    f.write(struct.pack('<II',len(json_bytes),0x4E4F534A)); f.write(json_bytes)
    f.write(struct.pack('<II',len(bin_bytes),0x004E4942)); f.write(bin_bytes)

# ---------------- Preview: 3/4 front + 3/4 rear painter render ----------------
def world_verts(name, verts, parent):
    if parent:
        return verts + np.asarray(wheel_centers[parent],float)
    return verts

def render(azimuth, W=900, H=640):
    img=Image.new('RGB',(W,H),(238,240,243)); draw=ImageDraw.Draw(img)
    elev=0.34
    ca,sa=math.cos(azimuth),math.sin(azimuth)
    ce,se=math.cos(elev),math.sin(elev)
    def proj(p):
        x,y,z=p
        xr=x*ca+z*sa; zr=-x*sa+z*ca          # rotate around Y
        yr=y*ce-zr*se; zr2=y*se+zr*ce        # tilt down
        scale=205
        return (W/2+xr*scale, H*0.72-yr*scale), zr2
    # ground shadow
    sh=[proj(np.array([x,0.001,z]))[0] for x,z in
        [(-1.15,2.35),(1.15,2.35),(1.15,-2.35),(-1.15,-2.35)]]
    draw.polygon(sh,fill=(205,209,214))
    light=np.array([0.45,0.80,0.55]); light/=np.linalg.norm(light)
    opaque=[]; transparent=[]; roof_tris=[]
    for name,mat,verts,faces,parent in parts:
        wv=world_verts(name,verts,parent)
        ns=normals(verts,faces)
        rgb,metal,rough,alpha,emis=MATERIALS[mat]
        for a,b,c in faces:
            pts=[]; depths=[]
            for i in (a,b,c):
                pt,d=proj(wv[i]); pts.append(pt); depths.append(d)
            n=np.mean(ns[[a,b,c]],axis=0)
            shade=0.55+0.45*max(0.0,float(np.dot(n,light)))
            if emis: shade=max(shade,0.95)
            base=np.array(rgb)*255
            col=tuple(np.clip(base*shade,0,255).astype(int))
            item=(float(np.mean(depths)),pts,col)
            (transparent if alpha<1.0 else roof_tris if name=='Roof' else opaque).append(item)
    for _,pts,col in sorted(opaque,key=lambda t:t[0]):
        draw.polygon(pts,fill=col)
    overlay=Image.new('RGBA',(W,H),(0,0,0,0)); od=ImageDraw.Draw(overlay)
    for _,pts,col in sorted(transparent,key=lambda t:t[0]):
        od.polygon(pts,fill=col+(150,))
    img=Image.alpha_composite(img.convert('RGBA'),overlay).convert('RGB')
    rd=ImageDraw.Draw(img)
    for _,pts,col in sorted(roof_tris,key=lambda t:t[0]):
        rd.polygon(pts,fill=col)
    return img

preview=Image.new('RGB',(1800,640),(238,240,243))
preview.paste(render(0.65),(0,0))            # front-left 3/4
preview.paste(render(math.pi-0.65),(900,0))  # rear-left 3/4
preview.save(OUT_PNG)

tri_count=sum(len(f) for _,_,_,f,_ in parts)
allv=np.vstack([world_verts(n,v,p) for n,_,v,_,p in parts])
print(f"parts={len(parts)} wheels={list(wheel_centers)} triangles={tri_count} glb_bytes={total}")
print("bounds_min",allv.min(axis=0).round(3),"bounds_max",allv.max(axis=0).round(3))
print("size_m",(allv.max(axis=0)-allv.min(axis=0)).round(3))
print(OUT_GLB)
print(OUT_PNG)
