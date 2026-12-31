import json, math, struct
import numpy as np
from PIL import Image, ImageDraw

OUT_GLB = "character-blue-tshirt.glb"
OUT_PNG = "character-blue-tshirt-preview.png"

MATERIALS = {
    "skin": ((0.72, 0.47, 0.32), 0.65),
    "skin_shadow": ((0.62, 0.39, 0.26), 0.7),
    "hair": ((0.035, 0.03, 0.03), 0.55),
    "tshirt_blue": ((0.035, 0.32, 0.72), 0.8),
    "jeans": ((0.055, 0.16, 0.30), 0.85),
    "shoe_grey": ((0.48, 0.49, 0.50), 0.75),
    "sole": ((0.82, 0.82, 0.80), 0.8),
    "backpack_dark": ((0.055, 0.09, 0.065), 0.85),
    "backpack_olive": ((0.28, 0.34, 0.16), 0.85),
    "dark": ((0.02, 0.015, 0.015), 0.5),
    "mouth": ((0.35, 0.13, 0.11), 0.6),
}

parts = []  # name, material, verts(list), faces(list)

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
        # Flip winding if signed volume says faces point inward.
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
    def ellipsoid(self, center, radii, rot=(0,0,0), lat=22, lon=30, power=1.0, jaw=False):
        center = np.asarray(center,float); radii=np.asarray(radii,float); R=rot_matrix(*rot)
        verts=[]
        for i in range(lat+1):
            theta = math.pi*i/lat
            for j in range(lon):
                phi = 2*math.pi*j/lon
                u = np.array([math.sin(theta)*math.cos(phi), math.cos(theta), math.sin(theta)*math.sin(phi)])
                if power != 1.0:
                    u = np.sign(u)*(np.abs(u)**power)
                p = u*radii
                if jaw and p[1] < 0:
                    # Narrow the lower face toward the chin.
                    t = min(1.0, -p[1]/radii[1])
                    p[0] *= (1-0.22*t)
                    p[2] *= (1-0.10*t)
                verts.append(center + R@p)
        faces=[]
        for i in range(lat):
            for j in range(lon):
                a=i*lon+j; b=i*lon+(j+1)%lon; c=(i+1)*lon+j; d=(i+1)*lon+(j+1)%lon
                faces.append((a,c,b)); faces.append((b,c,d))
        return self.add(verts,faces)
    def rounded_box(self, center, size, rot=(0,0,0)):
        return self.ellipsoid(center, np.asarray(size,float)/2, rot=rot, lat=24, lon=32, power=0.62)
    def tube(self, p1, p2, r1, r2=None, seg=22, cap=True, ellipse=(1.0,1.0)):
        if r2 is None: r2=r1
        p1=np.asarray(p1,float); p2=np.asarray(p2,float)
        axis=p2-p1; length=np.linalg.norm(axis); axis=axis/length
        helper=np.array([0,0,1.0]) if abs(axis[2])<0.9 else np.array([1.0,0,0])
        u=np.cross(axis,helper); u/=np.linalg.norm(u)
        v=np.cross(axis,u)
        verts=[]
        for p,r in [(p1,r1),(p2,r2)]:
            for j in range(seg):
                a=2*math.pi*j/seg
                verts.append(p+(u*math.cos(a)*ellipse[0]+v*math.sin(a)*ellipse[1])*r)
        faces=[]
        for j in range(seg):
            a=j; b=(j+1)%seg; c=seg+j; d=seg+(j+1)%seg
            faces.append((a,b,c)); faces.append((b,d,c))
        self.add(verts,faces)
        if cap:
            self.ellipsoid(p1,(r1*ellipse[0],r1,r1*ellipse[1]),lat=14,lon=seg)
            self.ellipsoid(p2,(r2*ellipse[0],r2,r2*ellipse[1]),lat=14,lon=seg)
        return self
    def rings(self, profile, seg=30):
        # profile: (y, rx, rz, zcenter)
        verts=[]
        for y,rx,rz,zc in profile:
            for j in range(seg):
                a=2*math.pi*j/seg
                verts.append([rx*math.cos(a), y, zc+rz*math.sin(a)])
        faces=[]
        for i in range(len(profile)-1):
            for j in range(seg):
                a=i*seg+j; b=i*seg+(j+1)%seg; c=(i+1)*seg+j; d=(i+1)*seg+(j+1)%seg
                faces.append((a,b,c)); faces.append((b,d,c))
        # caps
        y0,_,_,z0=profile[0]; y1,_,_,z1=profile[-1]
        cb=len(verts); verts.append([0,y0,z0])
        ct=len(verts); verts.append([0,y1,z1])
        last=(len(profile)-1)*seg
        for j in range(seg):
            faces.append((cb,(j+1)%seg,j))
            faces.append((ct,last+j,last+(j+1)%seg))
        return self.add(verts,faces)

def part(name, material, geo):
    parts.append((name, material, np.array(geo.v,float), geo.f))

# Torso / pelvis
g=Geo(); g.rings([
    (0.90,0.170,0.102,0),(0.97,0.183,0.110,0),(1.10,0.176,0.106,0.002),
    (1.24,0.192,0.116,0.002),(1.36,0.206,0.120,0),(1.43,0.190,0.108,0),
    (1.47,0.118,0.082,0)])
part("Torso_Blue_Tshirt","tshirt_blue",g)

g=Geo(); g.rings([
    (0.80,0.158,0.098,0),(0.88,0.182,0.110,0),(0.96,0.184,0.110,0),(1.00,0.172,0.104,0)])
part("Pelvis_Jeans","jeans",g)

# Neck, head, hair, face
g=Geo(); g.tube((0,1.39,0),(0,1.54,0.004),0.052,0.047)
part("Neck","skin",g)
g=Geo(); g.ellipsoid((0,1.605,0.004),(0.104,0.128,0.110),jaw=True)
part("Head","skin",g)
for side,s in [("L",-1),("R",1)]:
    g=Geo(); g.ellipsoid((s*0.104,1.600,0),(0.020,0.036,0.027))
    part(f"Ear_{side}","skin",g)
g=Geo()
g.ellipsoid((0,1.650,-0.026),(0.112,0.122,0.116))
g.ellipsoid((0,1.700,0.064),(0.098,0.047,0.052),rot=(-0.18,0,0))
g.ellipsoid((-0.055,1.715,0.035),(0.065,0.045,0.070),rot=(0,0,0.15))
part("Hair","hair",g)
for side,s in [("L",-1),("R",1)]:
    g=Geo(); g.ellipsoid((s*0.038,1.618,0.106),(0.013,0.0075,0.006))
    part(f"Eye_{side}","dark",g)
    g=Geo(); g.tube((s*0.018,1.648,0.108),(s*0.060,1.653,0.100),0.0052,0.0042,seg=10)
    part(f"Eyebrow_{side}","hair",g)
g=Geo(); g.ellipsoid((0,1.584,0.112),(0.015,0.030,0.020))
part("Nose","skin_shadow",g)
g=Geo(); g.tube((-0.026,1.536,0.103),(0.026,1.536,0.103),0.0042,seg=10)
part("Mouth","mouth",g)

# Arms in a relaxed A-pose, sleeves, hands and fingers
for side,s in [("L",-1),("R",1)]:
    shoulder=(s*0.195,1.405,0); sleeve_end=(s*0.262,1.238,0.004)
    elbow=(s*0.302,1.115,0.010); wrist=(s*0.340,0.865,0.018)
    g=Geo(); g.ellipsoid(shoulder,(0.078,0.078,0.078)); g.tube(shoulder,sleeve_end,0.074,0.064)
    part(f"UpperArm_Sleeve_{side}","tshirt_blue",g)
    g=Geo(); g.tube(sleeve_end,elbow,0.052,0.044)
    part(f"UpperArm_{side}","skin",g)
    g=Geo(); g.tube(elbow,wrist,0.044,0.034)
    part(f"Forearm_{side}","skin",g)
    g=Geo()
    g.ellipsoid((s*0.350,0.790,0.022),(0.040,0.078,0.021),rot=(0,0,s*0.08))
    for k,dx in enumerate([-0.027,-0.009,0.009,0.027]):
        x=s*0.350+dx
        g.tube((x,0.742,0.026),(x+dx*0.25,0.678-(0.008 if k in (0,3) else 0),0.030),0.0075,0.006,seg=10)
    g.tube((s*0.322,0.800,0.034),(s*0.306,0.742,0.045),0.009,0.007,seg=10)
    part(f"Hand_{side}","skin",g)

# Legs and shoes
for side,s in [("L",-1),("R",1)]:
    hip=(s*0.098,0.905,0); knee=(s*0.110,0.500,0.012); ankle=(s*0.120,0.145,0.002)
    g=Geo(); g.tube(hip,knee,0.086,0.064,ellipse=(0.92,1.0))
    part(f"Thigh_Jeans_{side}","jeans",g)
    g=Geo(); g.tube(knee,ankle,0.060,0.044,ellipse=(0.92,1.0))
    part(f"Shin_Jeans_{side}","jeans",g)
    g=Geo(); g.rounded_box((s*0.120,0.030,0.058),(0.116,0.045,0.300))
    part(f"ShoeSole_{side}","sole",g)
    g=Geo()
    g.rounded_box((s*0.120,0.070,0.052),(0.108,0.082,0.285))
    g.ellipsoid((s*0.120,0.075,0.176),(0.052,0.038,0.052))
    part(f"Shoe_{side}","shoe_grey",g)

# Backpack, pocket, handle and shoulder straps
g=Geo(); g.rounded_box((0,1.175,-0.205),(0.345,0.500,0.185))
part("Backpack","backpack_dark",g)
g=Geo(); g.rounded_box((0,1.095,-0.305),(0.245,0.300,0.055))
part("Backpack_Pocket","backpack_olive",g)
g=Geo(); g.tube((-0.055,1.430,-0.205),(0,1.478,-0.205),0.014,seg=12); g.tube((0,1.478,-0.205),(0.055,1.430,-0.205),0.014,seg=12)
part("Backpack_Handle","backpack_dark",g)
for side,s in [("L",-1),("R",1)]:
    pts=[(s*0.128,1.015,0.112),(s*0.138,1.245,0.124),(s*0.146,1.425,0.070),
         (s*0.142,1.472,-0.035),(s*0.132,1.360,-0.165)]
    g=Geo()
    for a,b in zip(pts,pts[1:]): g.tube(a,b,0.030,0.030,seg=16,ellipse=(1.15,0.55))
    part(f"Backpack_Strap_{side}","backpack_dark",g)
    g=Geo(); g.tube((s*0.128,1.025,0.132),(s*0.138,1.245,0.144),0.017,0.017,seg=14,ellipse=(1.1,0.45))
    part(f"Backpack_Strap_Olive_{side}","backpack_olive",g)
    g=Geo(); g.rounded_box((s*0.133,1.175,0.150),(0.045,0.060,0.018))
    part(f"Backpack_Buckle_{side}","dark",g)

# Compute smooth normals.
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
    "asset":{"version":"2.0","generator":"Rohit procedural character builder"},
    "scene":0,
    "scenes":[{"name":"Blue T-shirt Character","nodes":list(range(len(parts)))}],
    "nodes":[], "meshes":[], "materials":[], "accessors":[], "bufferViews":[],
    "buffers":[{"byteLength":0}],
}
for name in material_names:
    rgb,rough=MATERIALS[name]
    gltf["materials"].append({
        "name":name,
        "pbrMetallicRoughness":{"baseColorFactor":[*srgb_to_linear(rgb),1.0],
                                "metallicFactor":0.0,"roughnessFactor":rough},
        "doubleSided": name=="hair",
    })

binary=bytearray()
def add_buffer(data, target=None):
    while len(binary)%4: binary.append(0)
    off=len(binary); binary.extend(data)
    view={"buffer":0,"byteOffset":off,"byteLength":len(data)}
    if target: view["target"]=target
    gltf["bufferViews"].append(view)
    return len(gltf["bufferViews"])-1

for idx,(name,mat,verts,faces) in enumerate(parts):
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
    gltf["nodes"].append({"name":name,"mesh":idx})

gltf["buffers"][0]["byteLength"]=len(binary)
json_bytes=json.dumps(gltf,separators=(',',':')).encode()
json_bytes += b' '*((4-len(json_bytes)%4)%4)
bin_bytes=bytes(binary); bin_bytes += b'\x00'*((4-len(bin_bytes)%4)%4)
total=12+8+len(json_bytes)+8+len(bin_bytes)
with open(OUT_GLB,'wb') as f:
    f.write(struct.pack('<III',0x46546C67,2,total))
    f.write(struct.pack('<II',len(json_bytes),0x4E4F534A)); f.write(json_bytes)
    f.write(struct.pack('<II',len(bin_bytes),0x004E4942)); f.write(bin_bytes)

# Preview: front and back orthographic painter renders.
def render(angle):
    W,H=700,1000
    img=Image.new('RGB',(W,H),(255,255,255)); draw=ImageDraw.Draw(img)
    ca,sa=math.cos(angle),math.sin(angle)
    tris=[]
    light=np.array([0.35,0.75,0.65]); light/=np.linalg.norm(light)
    for name,mat,verts,faces in parts:
        ns=normals(verts,faces)
        for a,b,c in faces:
            pts=[]; depths=[]
            for i in (a,b,c):
                x,y,z=verts[i]
                xr=x*ca+z*sa; zr=-x*sa+z*ca
                pts.append((W/2+xr*560, H-55-y*520)); depths.append(zr)
            n=np.mean(ns[[a,b,c]],axis=0)
            nr=np.array([n[0]*ca+n[2]*sa,n[1],-n[0]*sa+n[2]*ca])
            shade=0.58+0.42*max(0,float(np.dot(nr,light)))
            base=np.array(MATERIALS[mat][0])*255
            col=tuple(np.clip(base*shade,0,255).astype(int))
            tris.append((np.mean(depths),pts,col))
    for _,pts,col in sorted(tris,key=lambda t:t[0]):
        draw.polygon(pts,fill=col)
    return img

preview=Image.new('RGB',(1400,1000),(255,255,255))
preview.paste(render(0.35),(0,0))
preview.paste(render(math.pi-0.35),(700,0))
preview.save(OUT_PNG)

tri_count=sum(len(f) for _,_,_,f in parts)
print(f"parts={len(parts)} triangles={tri_count} glb_bytes={total}")
print(OUT_GLB)
print(OUT_PNG)
