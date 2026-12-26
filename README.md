# blender-plate-kit

Build layered armor, horns, blades and other plated shapes in Blender from a short Python script. One file, no dependencies beyond Blender.

![Two layered pauldrons rendered with the kit](examples/pauldrons.png)

You describe a guide volume, such as an arm or a torso, and wrap plates around it by angle and height. Thickness and bevels stay as live modifiers, so you can keep editing the result by hand.

## Use it

Copy `platekit.py` next to your script.

```python
import platekit as pk

steel = pk.material("Steel", (.10, .11, .13), metallic=1, roughness=.32, wear=(.55, .57, .62))

# t, center, half width, front depth, back depth
arm = pk.Axis([
    (0, (.18, 0, .33), .072, .078, .078),
    (1, (.21, 0, .10), .055, .060, .060),
])

guard = pk.axis_plate("Guard_L", arm, steel, angle=90, half=100, t0=.05, t1=.5, out=.02, keel=.008)
pk.mirror([guard])  # creates Guard_R
```

Units are meters, Z is up and the model faces -Y. Angle 0 is the front, 90 points to +X.

| Function | Makes |
| --- | --- |
| `Axis`, `volume` | A guide volume and a solid body that follows it |
| `axis_plate` | A plate around an `Axis`, with tips, flares, a keel or flutes |
| `plate` | A plate from your own surface `f(u, v)` |
| `tube` | Horns, fingers, grips, trims |
| `loft` | Blades and anything with a changing section |
| `mirror` | The other side, from `*_L` to `*_R` |
| `material` | A PBR material with optional edge wear and grain |
| `studio`, `photo` | Backdrop, lights and a Cycles render |

## Example and tests

```
blender --background --factory-startup --python examples/pauldrons.py
blender --background --factory-startup --python-exit-code 1 --python tests/test_platekit.py
```

The example writes the image above, a `.blend` and a `.glb`.

## Limits

- Tested on Blender 5.2 LTS on Windows. Other versions are untested.
- Edge wear, grain and noise are shader nodes. A GLB only carries the base values, so bake them if you need them elsewhere.
- Meshes are meant for renders. For a game, reduce triangles and lay out UVs first.
- `mirror` expects objects without a transform, as the kit creates them.

## Contributing

Bug reports and pull requests are welcome. Include the Blender version and a small script that shows the problem, and run the tests before sending a change.

## License

[MIT](LICENSE)
