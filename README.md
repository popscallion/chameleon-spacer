# Chameleon Ultra thin spacer

A replacement middle spacer for the [Chameleon Ultra](https://github.com/RfidResearchGroup/ChameleonUltra) RFID
emulator that makes the device 0.5 mm thinner, and, with thinner screw heads, about 1 mm thinner in all.

![The spacer's main-board face over the components it clears](docs/clearance-map.png)

## How the device stacks, and where the 0.5 mm comes from

The Chameleon Ultra is two boards with a printed spacer between them:

- the **main board**, whose inner face carries the USB-C socket, the two buttons and the 302020 LiPo cell; four brass
  threaded posts stand 2.0 mm proud of it;
- the **spacer**, 3.6 mm thick on the original, a frame around the cell;
- the **antenna board** (the 125 kHz coil), which rests on the spacer. Four small screws pass through it into the posts.

The posts stop short of the antenna board, so the spacer alone sets the gap between the boards. The tallest part in
that gap is the USB-C socket, 3.0 mm (measured). This spacer is **3.1 mm**: 0.1 mm over the socket, 0.4 mm over the
2.7 mm cell.

## Fitting it

| Part | Original | With this spacer |
|---|---|---|
| Spacer | 3.6 mm | 3.1 mm |
| Screws | 5.5 mm long, 1.0 mm head | 5 mm long, wafer head 0.5 mm or less, 2.4 mm across or more; thread: see below |
| Stack, board faces to board faces | 5.6 mm | 5.1 mm |

- **Screw thread: try one by hand before buying four.** An M1.4 screw does not hold in the posts (tried). M1.6 × 0.35 is
  the likely size, judged from photographs of an original screw beside one of known size, and not yet confirmed by
  fitting one. Never force a screw: the posts are soldered in, and two of them carry the antenna.
- **Screw length.** The stack the screw passes through is the antenna board (1.0), the gap (3.1) and the post standing
  in the main board (1.0): 5.1 mm. A 5 mm screw ends 0.1 mm inside the main board's outer face, as the original 5.5 mm
  screw does in the original 5.6 mm stack. The original screws are 0.4 mm too long here and would push on the main
  board's front overlay. Use machine screws: the posts are threaded.
- **Screw heads.** The screw holes in the antenna board are 1.8 mm, on 3.0 mm pads, so a head narrower than about
  2.4 mm grips very little. Wafer (ultra-thin pan) heads are what to ask for: M1.6 × 5 screws are
  sold with cross-drive heads listed as 0.5 mm high and 3.0 mm across; an ordinary M1.6 head is about twice as high.
- **The screws carry the antenna.** The two posts at the far end from the USB-C socket connect the antenna board's
  coil to the main board (schematic page 2: `P_LF_ANT_DRV`, `P_LF_ANT_RAW`); the two at the USB-C end carry nothing.
  The screw heads must bear on the antenna board's pads. Do not countersink the two far holes: a countersink cuts
  into the plated barrel and its pad, and one of the coil's traces reaches its pad on the outer face. The spacer takes
  the screws' clamping force, so a material that creeps (PLA, warm) can loosen that contact over time.
- **Buttons.** The switches' stems pass through the antenna board; with a gap 0.5 mm smaller they stand 0.5 mm further
  proud of it.

## The far end

Past the boards' far edge the spacer ends in a full-width round end with a 2.5 mm hole on the center line, 1.2 mm
clear of the boards. Its outline runs on from the boards' own corner arcs with no step: the two corner arcs and the
end arc are joined by their common tangents. Beyond the boards' outline the end is as thick as the whole stack,
5.1 mm, so its faces sit flush with the outer faces of both boards (the main board's domed front overlay stands proud
of it), and it stays 0.2 mm off the boards' edges, so they drop into it. Its outer edge is a full round (2.55 mm, half
the stack). Toward each of the boards' sides the end fades: over the last 60 degrees of its arc its height and its
round ease smoothly down to the spacer's own thickness, so it runs into the band between the boards with no flat end
faces. The end is drawn as a sweep around its arc's center whose cross-section changes along the arc
(`end_sweep` in `spacer.scad`). The hole's mouths are chamfered 0.5 mm at 45 degrees, cut after the end is shaped,
with a bridge of material between the hole and the seam. The hole's ligament (from the hole to the end) is 3.3 mm.
Arcs are drawn at 1 degree or 0.1 mm per facet, whichever is coarser.

`docs/lanyard/` keeps the sketches the end was chosen from, and `edge-rounds.png` the edge radii compared.

![The chosen end, assembled and alone](docs/lanyard/chosen-end.png)

## Printing it

`out/spacer-print.stl` lies with the far end's top face on the bed. The face under the antenna board then sits 1.0 mm
above the bed and needs supports (organic supports with an interface layer suit it), and so does the lower half of the
end's full round; the reliefs face up and need none. The round end prints best by a process that needs no supports
(resin, or powder-bed nylon) or milled. Sand that face flat after removing the supports: the antenna board seats on
it. PETG or stiffer; fine layers (0.12 mm) suit the 1.1 mm roofs over the switches. The window's corners are 0.6 mm
round, and no wall is thinner than 0.8 mm. Where the reliefs come closer than that to a hole or to each other, the two
are made one: each post hole at the USB-C end opens into its switch's relief, each switch's relief into the USB-C
notch, and the pad relief beside each ear into the post hole. A wall there could not be thickened without the part
landing on a pad. Milled from a plastic sheet it takes two setups, one for each face. Keep it non-metallic: a metal
frame sits between the two coils and needs ferrite shielding on the high-frequency side.

## Files to print or order

| File | For |
|---|---|
| `out/spacer.stl` | the part as it sits in the device (main-board face down), binary STL, millimeters: for printing services and slicers |
| `out/spacer-print.stl` | the same part turned over for a home printer: the far end's top face on the bed. **Copies downloaded before 2026-12-26 may be a mirror image** (corrected 2026-12-25), which lands on three components: print this one instead |
| `out/spacer.3mf` | the part as it sits, 3MF (units carried in the file) |
| `out/spacer.step` | `make step`: a STEP solid for machining services that take STEP only. It is faceted (the mesh's triangles sewn into one closed solid), about 60 MB (11 MB zipped as `out/spacer.step.zip`), so it is made on demand and not kept here |

A smooth (B-rep) STEP would need the part drawn in a B-rep CAD kernel; OpenSCAD writes meshes only.

## Building and checking

```sh
make            # out/spacer.stl, out/spacer-print.stl, out/spacer.3mf
make pictures   # the two pictures in docs/
make step       # out/spacer.step (faceted, about 60 MB) and out/spacer.step.zip
make check      # the spacer against the boards; non-zero exit on any failure
make selftest   # plants 41 faults and expects the check to catch each; nine sound parts must pass
make keepouts   # re-read board/keepouts.json from the Gerbers
```

Needs [OpenSCAD](https://openscad.org) (a 2026 snapshot; the older 2021.01 is not tested, and its geometry engine takes
a minute or more for each build) and [uv](https://docs.astral.sh/uv/); the pictures need `rsvg-convert` and a display.
`tools/check.py` reads the part OpenSCAD builds, not the numbers it was built from. Everything the part must make room for
is a space of its own size and height, taken from the boards' data and the measurements below, and nothing of the part may
stand in it:

| Row | Passes when |
|---|---|
| boards | nothing stands in either board's place or within 0.15 mm of its edge, and each board rests on flat ground beside all four posts, 3.1 mm apart |
| contact | nothing touches a component on the main board: 1.0 mm of height over each pad cluster (grown 0.25 mm) and the bodies between, 2.0 mm over the switches |
| posts, buttons | each post, the screw above it and each switch's stem pass with 0.2 mm or more to spare, all the way through |
| usb | the notch clears the socket's body by 0.2 mm; the socket clears the antenna board by 0.1 mm |
| battery | a 20 × 20 mm cell, grown 0.2 mm a side, fits the window over its whole height |
| posts_short | the posts stop 0.5 mm or more under the antenna board, so the spacer sets the gap |
| screw | the screw's tip stays inside the main board, with 2.5 mm or more of thread engaged |
| outline | the part stays within the board outline but for the far end |
| whole | the two rails, the bridge behind the socket, the bar at the far end and the end itself are there, not cut through |
| end | the thickened end is flush with both boards' outer faces, no higher, and the lanyard hole is open and ringed with material |
| wall | no wall or roof is thinner than 0.8 mm (two 0.4 mm lines), whichever way it lies; a spot smaller than 1.5 mm², both sides together, is let pass (the raised end runs out in four such ridges, up to 0.25 mm high) |
| mesh | the part is one closed piece, both as written and as a slicer reads it, with corners within 10 µm welded |
| files | `out/spacer.stl` and `out/spacer.3mf` are this part, and `out/spacer-print.stl` is this part turned over, not mirrored |

It cannot say whether the estimates below are right: the first test print does.

## Where the numbers come from

Each number in `spacer.scad` is marked where it is set:

- **GERBER**: measured from the published V1.0 Gerbers in `board/` by `tools/keepouts.py`. The board outline
  (24.30 × 40.45 mm, 5.8 mm corners), the four post holes (a 15.0 × 31.45 mm pattern), the switch and socket footprints,
  and every component pad on the main board's inner face.
- **CALIPER**: measured on a unit. Spacer 3.6 mm, socket 3.0 mm, posts 2.0 mm, antenna board 1.0 mm, cell
  20 × 20 × 2.7 mm.
- **DATASHEET**: the USB-C socket's body (an HRO TYPE-C-31-M-12 matches the footprint; the schematic names no part).
- **ESTIMATE**: to be confirmed by the first test print. The switch bodies' height (the 2.0 mm relief over them), the
  posts' diameter (2.5 mm), the main board's thickness (taken as the antenna board's 1.0 mm), the parts' heights under
  the far end.

## License and sources

GPL-3.0 (`LICENSE`), as the Chameleon Ultra's hardware is, but for `tools/mesh_check.py` and `tools/walls.py`, which are MIT-0. `board/` holds RfidResearchGroup's published Gerbers and
schematic for the Ultra, V1.0, unchanged
([hardware/ultra](https://github.com/RfidResearchGroup/ChameleonUltra/tree/main/hardware/ultra), GPL-3.0). The
spacer is drawn from those files and from measurements of a unit; community frames (such as the "ChameleonUltra
Keyring" frame on Printables) were looked at for comparison, and none of their geometry is used.
