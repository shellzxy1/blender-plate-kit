"""Armor plates, tubes, lofts and a render studio for Blender, from Python.

Conventions: meters, Z up, the model faces -Y. Angle 0 is the front and positive
angles go towards +X. Modifiers stay live, so results remain editable.
"""
import math
import re

import bmesh
import bpy
from mathutils import Vector as V


def _interp(stations, t):
    """Catmull-Rom over [(t, values...)]. Outside the range it holds the end value."""
    t = min(max(t, stations[0][0]), stations[-1][0])
    last = len(stations) - 1
    i = next((k for k in range(last - 1) if t <= stations[k + 1][0]), last - 1)
    p0, p1, p2, p3 = stations[max(i - 1, 0)], stations[i], stations[i + 1], stations[min(i + 2, last)]
    h = p2[0] - p1[0]
    s = (t - p1[0]) / h
    out = []
    for a, b, c, d in zip(p0[1:], p1[1:], p2[1:], p3[1:]):
        m1 = (c - a) / (p2[0] - p0[0]) * h
        m2 = (d - b) / (p3[0] - p1[0]) * h
        out.append((2*s**3 - 3*s**2 + 1)*b + (s**3 - 2*s**2 + s)*m1
                   + (3*s**2 - 2*s**3)*c + (s**3 - s**2)*m2)
    return out


class Axis:
    """Guide volume made of stations (t, center, half_width, front_depth, back_depth)."""

    def __init__(self, stations, front=(0, -1, 0)):
        self.stations = [(t, *c, w, f, b) for t, c, w, f, b in stations]
        if any(a[0] >= b[0] for a, b in zip(self.stations, self.stations[1:])) or len(stations) < 2:
            raise ValueError("Axis needs two or more stations with increasing t.")
        direction = (V(self.stations[-1][1:4]) - V(self.stations[0][1:4])).normalized()
        f = V(front)
        self.front = (f - direction * f.dot(direction)).normalized()
        self.side = self.front.cross(direction).normalized()
        if self.side.x < -1e-4:  # positive angles always go towards +X
            self.side = -self.side

    def center(self, t):
        return V(_interp(self.stations, t)[:3])

    def point(self, t, degrees, out=0.0):
        """Point on the volume at t and an angle, pushed outwards by `out`."""
        x, y, z, width, front, back = _interp(self.stations, t)
        a = math.radians(degrees)
        depth = front if math.cos(a) >= 0 else back
        return (V((x, y, z)) + self.side * math.sin(a) * (width + out)
                + self.front * math.cos(a) * (depth + out))


def _object(name, verts, faces, mat, smooth_angle=35):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.validate()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _normals_out(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def _bevel(ob, width):
    b = ob.modifiers.new("Bevel", "BEVEL")
    b.width, b.segments, b.limit_method, b.angle_limit = width, 2, "ANGLE", math.radians(40)
    b.harden_normals = True


def loft(name, rings, mat=None, bevel=0.0, smooth_angle=35):
    """Join closed rings that share a point count, and cap both ends."""
    n = len(rings[0])
    if len(rings) < 2 or any(len(r) != n for r in rings):
        raise ValueError("loft needs two or more rings with the same number of points.")
    verts = [p for r in rings for p in r]
    faces = [(i*n + j, i*n + (j+1) % n, (i+1)*n + (j+1) % n, (i+1)*n + j)
             for i in range(len(rings) - 1) for j in range(n)]
    faces += [tuple(range(n))[::-1], tuple(range(len(verts) - n, len(verts)))]
    ob = _object(name, verts, faces, mat, smooth_angle)
    _normals_out(ob)
    if bevel:
        _bevel(ob, bevel)
    return ob


def volume(name, axis, t0, t1, mat=None, out=0.0, sides=24, steps=14):
    """Solid body that follows an Axis: torso, arm, neck, helmet base."""
    return loft(name, [[axis.point(t0 + (t1-t0)*i/steps, 360*j/sides, out) for j in range(sides)]
                       for i in range(steps + 1)], mat, smooth_angle=60)


def curve(points, n):
    """Resample points into n + 1 positions along a smooth curve."""
    stations = [(i, *p) for i, p in enumerate(points)]
    return [V(_interp(stations, (len(points) - 1) * i / n)) for i in range(n + 1)]


def tube(name, points, radii, mat=None, n=24, sides=10, flat=1.0, closed=False, ref=(0, 1, 0)):
    """Sweep with a variable radius. flat < 1 squashes the section along `ref`."""
    pts = [V(p) for p in points] if closed else curve(points, n)
    stations = [(i, r) for i, r in enumerate(radii)] if len(radii) > 1 else None
    rings, k = [], len(pts)
    for i, p in enumerate(pts):
        before, after = ((pts[i-1], pts[(i+1) % k]) if closed
                         else (pts[max(i-1, 0)], pts[min(i+1, k-1)]))
        d = (after - before).normalized()
        r = _interp(stations, (len(radii)-1) * i / (k-1))[0] if stations else radii[0]
        w = V(ref) - d * d.dot(V(ref))
        w = (w if w.length > 1e-3 else d.orthogonal()).normalized()
        q = d.cross(w)
        rings.append([p + q*math.cos(a)*r + w*math.sin(a)*r*flat
                      for a in (2*math.pi*j/sides for j in range(sides))])
    if not closed:
        return loft(name, rings, mat, smooth_angle=60)
    faces = [(i*sides + j, i*sides + (j+1) % sides,
              ((i+1) % k)*sides + (j+1) % sides, ((i+1) % k)*sides + j)
             for i in range(k) for j in range(sides)]
    ob = _object(name, [p for r in rings for p in r], faces, mat, 60)
    _normals_out(ob)
    return ob


def plate(name, f, mat=None, nu=16, nv=8, thickness=0.007, bevel=0.002,
          trim=None, trim_radius=0.0035, inside=None):
    """Surface f(u in [-1, 1], v in [0, 1]) with thickness, bevel and an optional trim.

    trim is a material for a tube around the border. inside is a point behind the
    plate; it decides which way the plate faces and grows.
    """
    grid = [[f(2*i/nu - 1, j/nv) for i in range(nu + 1)] for j in range(nv + 1)]
    m = nu + 1
    faces = [(j*m+i, j*m+i+1, (j+1)*m+i+1, (j+1)*m+i) for j in range(nv) for i in range(nu)]
    cu, cv = nu // 2, nv // 2
    normal = (grid[cv][cu+1] - grid[cv][cu-1]).cross(grid[cv+1][cu] - grid[cv-1][cu])
    if inside is not None and normal.dot(grid[cv][cu] - V(inside)) < 0:
        faces = [face[::-1] for face in faces]
    ob = _object(name, [p for row in grid for p in row], faces, mat)
    s = ob.modifiers.new("Thickness", "SOLIDIFY")
    s.thickness, s.offset, s.use_even_offset = thickness, -1, False
    if bevel:
        _bevel(ob, bevel)
    if trim:
        border = (grid[0] + [row[-1] for row in grid[1:]] + grid[-1][-2::-1]
                  + [row[0] for row in grid[-2:0:-1]])
        tube(name + "_Trim", border, [trim_radius], trim, sides=6, closed=True)
    return ob


def axis_plate(name, axis, mat, angle, half, t0, t1, out=0.01, half1=None, point0=0, point1=0,
               flare0=0, flare1=0, keel=0, keel_sharpness=2, puff=0, flutes=None, **kw):
    """Plate wrapped around an Axis, centered on `angle` and `half` degrees to each side.

    half1: half angle at the t1 end. point0/point1: central tip on each edge, in t.
    flare0/flare1: outward sweep on each edge. keel: central ridge (higher
    keel_sharpness, narrower ridge). flutes: (count, depth).
    Other keywords go to plate().
    """
    if flutes:
        kw["nu"] = max(kw.get("nu", 16), flutes[0]*8)
    end = half if half1 is None else half1

    def f(u, v):
        c = 1 - abs(u)
        t = (t0 + point0*c)*(1-v) + (t1 + point1*c)*v
        o = (out + flare0*(1-v)**3 + flare1*v**3 + keel*c**keel_sharpness
             + puff*math.sin(math.pi*v)*math.cos(math.pi*u/2))
        if flutes:
            o += flutes[1]*abs(math.sin(u*math.pi*flutes[0]/2))*max(math.sin(math.pi*v), 0)**.5
        return axis.point(t, angle + u*(half*(1-v) + end*v), o)
    return plate(name, f, mat, inside=axis.center((t0+t1)/2), **kw)


def mirror(objects):
    """Copy objects across X=0, from *_L to *_R, with correct normals.

    Expects objects without a transform, as this module creates them.
    """
    objects = list(objects)
    bad = [ob.name for ob in objects if not re.search(r"_L(?=_|$)", ob.name)]
    if bad:
        raise ValueError(f"mirror needs _L in the name: {bad}")
    copies = []
    for ob in objects:
        name = re.sub(r"_L(?=_|$)", "_R", ob.name)
        me = ob.data.copy()
        me.name = name
        for v in me.vertices:
            v.co.x = -v.co.x
        me.flip_normals()
        c = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(c)
        for m in ob.modifiers:
            n = c.modifiers.new(m.name, m.type)
            for p in m.bl_rna.properties:
                if not p.is_readonly and p.identifier not in {"name", "type"}:
                    setattr(n, p.identifier, getattr(m, p.identifier))
        copies.append(c)
    return copies


def material(name, color, metallic=0.0, roughness=0.4, coat=0.0, glow=0.0, wear=None,
             alpha=1.0, grain=0.0):
    """Principled material with roughness noise.

    wear: color of the worn edges (Cycles only, it uses Pointiness). Noise, wear and
    grain are shader nodes: a GLB export only carries the base values.
    """
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    e = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED").inputs
    e["Base Color"].default_value = (*color, 1)
    e["Metallic"].default_value, e["Roughness"].default_value = metallic, roughness
    e["Coat Weight"].default_value, e["Coat Roughness"].default_value = coat, 0.08
    e["Alpha"].default_value = alpha
    if glow:
        e["Emission Color"].default_value, e["Emission Strength"].default_value = (*color, 1), glow
        return m
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 14, 8
    coord = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])
    r = nt.nodes.new("ShaderNodeMapRange")
    r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = roughness*0.65, min(roughness*1.5, 1)
    nt.links.new(noise.outputs["Fac"], r.inputs["Value"])
    nt.links.new(r.outputs["Result"], e["Roughness"])
    if grain:
        g = nt.nodes.new("ShaderNodeTexVoronoi")
        g.inputs["Scale"].default_value = 170
        nt.links.new(coord.outputs["Object"], g.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = grain, 0.003
        nt.links.new(g.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], e["Normal"])
    if wear:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        ramp = nt.nodes.new("ShaderNodeMapRange")
        ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.53, 0.62
        nt.links.new(geo.outputs["Pointiness"], ramp.inputs["Value"])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(ramp.outputs["Result"], mul.inputs[0])
        nt.links.new(noise.outputs["Fac"], mul.inputs[1])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        colors = [s for s in mix.inputs if s.type == "RGBA"]
        colors[0].default_value, colors[1].default_value = (*color, 1), (*wear, 1)
        nt.links.new(mul.outputs[0], mix.inputs[0])
        nt.links.new(next(s for s in mix.outputs if s.type == "RGBA"), e["Base Color"])
    return m


def studio(height, backdrop=(0.020, 0.023, 0.030), rim=(0.45, 0.75, 1.0)):
    """Curved backdrop and four area lights, scaled to the height of the model."""
    sc, h = bpy.context.scene, height
    mat = material("Studio_Backdrop", backdrop)
    e = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Roughness"]
    mat.node_tree.links.remove(e.links[0])  # plain roughness: the noise stains the backdrop
    e.default_value = .75
    profile = [(-6*h, 0), (1.6*h, 0), (2.1*h, .12*h), (2.4*h, .5*h), (2.5*h, 4*h)]
    back = _object("Studio_Backdrop", [(x*h, y, z) for y, z in profile for x in (-7, 7)],
                   [(2*i, 2*i+1, 2*i+3, 2*i+2) for i in range(4)], mat, 180)
    back.modifiers.new("Smooth", "SUBSURF").render_levels = 3

    def area(name, pos, size, power, color):
        light = bpy.data.lights.new(name, "AREA")
        light.shape, light.size, light.size_y = "RECTANGLE", size[0]*h, size[1]*h
        light.energy, light.color = power*h*h, color
        o = bpy.data.objects.new(name, light)
        o.location = V(pos)*h
        o.rotation_euler = (V((0, 0, .55*h)) - o.location).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(o)
    area("Light_Key", (-1.3, -1.6, 1.7), (.8, 1.4), 80, (1, .96, .9))
    area("Light_Fill", (1.7, -1.4, .8), (.7, 1.8), 34, (.8, .88, 1))
    area("Light_Rim_L", (1.3, 1.3, 1.5), (.4, 1.8), 130, rim)
    area("Light_Rim_R", (-1.3, 1.3, 1.3), (.4, 1.8), 90, rim)
    sc.world = sc.world or bpy.data.worlds.new("World")
    sc.world.use_nodes = True
    bg = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value, bg.inputs[1].default_value = (.5, .6, .8, 1), .12


def photo(path, position, target, lens=70, size=(1080, 1350), samples=96):
    """Render a still with Cycles, on the GPU when there is one."""
    sc = bpy.context.scene
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    cam.location, cam.data.lens = position, lens
    cam.rotation_euler = (V(target) - V(position)).to_track_quat("-Z", "Y").to_euler()
    sc.render.engine = "CYCLES"
    pref = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            pref.compute_device_type = kind
            pref.get_devices()
        except TypeError:  # this build does not offer that backend
            continue
        if any(d.type == kind for d in pref.devices):
            for d in pref.devices:
                d.use = d.type == kind
            sc.cycles.device = "GPU"
            break
    sc.cycles.samples, sc.cycles.use_denoising = samples, True
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
