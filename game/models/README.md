# Open World Game 3D Models

GLB model files are stored as base64 text (`.glb.b64`) because they were uploaded through a text-only tool.
Decode each one to get the real `.glb` file:

```bash
base64 -d cow-model.glb.b64 > cow-model.glb
base64 -d goat-model.glb.b64 > goat-model.glb
base64 -d goat-black-model.glb.b64 > goat-black-model.glb
base64 -d car-model.glb.b64 > car-model.glb
cat mountain-model.glb.b64.part1 mountain-model.glb.b64.part2 mountain-model.glb.b64.part3 | base64 -d > mountain-model.glb
base64 -d character-blue-tshirt.glb.b64 > character-blue-tshirt.glb
```

On Windows PowerShell:

```powershell
[IO.File]::WriteAllBytes("cow-model.glb", [Convert]::FromBase64String((Get-Content cow-model.glb.b64 -Raw)))
```

Each `make_*.py` script (Python + numpy + Pillow) regenerates its GLB and preview PNG beside the script.

## Models

- `character-blue-tshirt.glb` - young man, blue t-shirt, jeans, backpack, A-pose, about 1.73 m tall. Separate named body parts, no rig.
- `car-model.glb` - deep red Indian hatchback/SUV, 4.07 m long. Wheels are separate nodes `Wheel_FL/FR/RL/RR` with hub origins, spin on X axis. Interior seats and right-hand steering included.
- `mountain-model.glb` - 50 m peak, 160 x 160 m footprint, snow cap, pine trees, boulders, dirt path. Nodes: Mountain, PineTrees, Boulders, DirtPath.
- `cow-model.glb` - desi cow with hump, horns, udder, tail. Legs `Leg_FL/FR/RL/RR`, Head and Tail are separate nodes for walk animation.
- `goat-black-model.glb` - black Bengal goat with white patches, socks and tail tip. Same nodes as white goat.
- `goat-model.glb` - Bengal goat with beard, drooping ears, upright tail. Legs `Leg_FL/FR/RL/RR`, Head and Tail separate.

All models: Y up, front facing +Z, origin at ground centre, nothing below y=0.
These are code-built stylized low-poly models, not photo-real scans.
