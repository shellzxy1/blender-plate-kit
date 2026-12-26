"""A pair of layered pauldrons.

blender --background --factory-startup --python examples/pauldrons.py
Writes pauldrons.png, pauldrons.blend and pauldrons.glb next to this file.
"""
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import platekit as pk  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)

steel = pk.material("Steel", (.10, .11, .13), metallic=1, roughness=.32, wear=(.55, .57, .62))
brass = pk.material("Brass", (.60, .36, .12), metallic=1, roughness=.28)
cloth = pk.material("Cloth", (.025, .025, .032), roughness=.9, grain=.4)

# The left arm, from the shoulder down: t, center, half width, front depth, back depth.
arm = pk.Axis([
    (0.00, (.150, 0, .370), .030, .035, .035),
    (0.25, (.180, 0, .330), .072, .078, .078),
    (0.60, (.200, 0, .240), .070, .076, .076),
    (1.00, (.215, 0, .100), .055, .060, .060),
])

parts = [pk.volume("Arm_L", arm, 0, 1, cloth)]
# Upper plates sit further out, so they overlap the lower ones like roof tiles.
for name, t0, t1, out, half in (("Cap_L", .04, .46, .026, 105),
                                ("Lame1_L", .38, .64, .017, 98),
                                ("Lame2_L", .57, .82, .008, 90)):
    parts.append(pk.axis_plate(name, arm, steel, 90, half, t0, t1, out=out, point1=.05,
                               flare1=.006, keel=.008, keel_sharpness=4, nu=32, trim=brass,
                               thickness=.004))
    parts.append(bpy.data.objects[name + "_Trim"])
pk.mirror(parts)

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=str(HERE / "pauldrons.glb"), export_apply=True, use_selection=True)
pk.studio(.42)
pk.photo(HERE / "pauldrons.png", (.55, -1.45, .55), (0, 0, .22), size=(1200, 800))
bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "pauldrons.blend"))
