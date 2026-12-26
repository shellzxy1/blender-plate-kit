"""blender --background --factory-startup --python-exit-code 1 --python tests/test_platekit.py"""
import sys
import tempfile
import unittest
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector as V

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import platekit as pk  # noqa: E402


def evaluated(ob):
    """(signed volume, border edges, min corner, max corner) with modifiers applied."""
    graph = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    bm.from_object(ob, graph)
    corners = [f(v.co[i] for v in bm.verts) for f in (min, max) for i in range(3)]
    result = bm.calc_volume(signed=True), sum(not e.is_manifold for e in bm.edges), corners[:3], corners[3:]
    bm.free()
    return result


class PlateKit(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.axis = pk.Axis([(0, (.3, 0, 1), .1, .12, .08), (1, (.3, 0, 0), .1, .12, .08)])

    def assertNear(self, a, b):
        self.assertLess((V(a) - V(b)).length, 1e-5)

    def test_axis_angles(self):
        self.assertNear(self.axis.point(0, 0), (.3, -.12, 1))
        self.assertNear(self.axis.point(0, 90), (.4, 0, 1))
        self.assertNear(self.axis.point(0, 180), (.3, .08, 1))
        self.assertNear(self.axis.point(0, 90, out=.05), (.45, 0, 1))

    def test_axis_rejects_unsorted_stations(self):
        with self.assertRaises(ValueError):
            pk.Axis([(1, (0, 0, 0), 1, 1, 1), (0, (0, 0, 1), 1, 1, 1)])

    def test_solids_are_closed_and_face_out(self):
        ring = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
        solids = [
            pk.volume("Body", self.axis, 0, 1),
            pk.tube("Horn", [(0, 0, 0), (0, .1, .3), (0, .3, .5)], [.05, .03, .01]),
            pk.tube("Ring", ring, [.05], closed=True),
            pk.axis_plate("Plate", self.axis, None, 90, 80, .1, .6, keel=.01, flutes=(3, .004)),
        ]
        for ob in solids:
            with self.subTest(ob.name):
                size, border, _, _ = evaluated(ob)
                self.assertGreater(size, 0)
                self.assertEqual(border, 0)

    def test_plate_grows_inwards(self):
        ob = pk.axis_plate("Plate", self.axis, None, 90, 60, .2, .8, out=.02, thickness=.01, bevel=0)
        self.assertAlmostEqual(evaluated(ob)[3][0], .42, places=4)

    def test_mirror(self):
        trim = pk.material("Trim", (1, 1, 1))
        left = pk.axis_plate("Guard_L", self.axis, None, 90, 60, .2, .8, trim=trim)
        copies = pk.mirror([left, bpy.data.objects["Guard_L_Trim"]])
        self.assertEqual([c.name for c in copies], ["Guard_R", "Guard_R_Trim"])
        a, b = evaluated(left), evaluated(copies[0])
        self.assertAlmostEqual(a[0], b[0], places=6)
        self.assertAlmostEqual(a[3][0], -b[2][0], places=5)
        with self.assertRaises(ValueError):
            pk.mirror([pk.volume("Body", self.axis, 0, 1)])

    def test_glb_round_trip(self):
        ob = pk.axis_plate("Plate", self.axis, pk.material("Steel", (.1, .1, .1), wear=(1, 1, 1)),
                           90, 60, .2, .8)
        _, _, low, high = evaluated(ob)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "plate.glb")
            bpy.ops.export_scene.gltf(filepath=path, export_apply=True)
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath=path)
        back = next(o for o in bpy.data.objects if o.type == "MESH")
        bpy.context.view_layer.update()
        points = [back.matrix_world @ v.co for v in back.data.vertices]
        self.assertLess((V([min(p[i] for p in points) for i in range(3)]) - V(low)).length, 1e-4)
        self.assertLess((V([max(p[i] for p in points) for i in range(3)]) - V(high)).length, 1e-4)


result = unittest.TextTestRunner(verbosity=2).run(
    unittest.defaultTestLoader.loadTestsFromTestCase(PlateKit))
if not result.wasSuccessful():
    raise SystemExit(1)
