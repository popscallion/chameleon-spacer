# Chameleon Ultra thin spacer

A replacement middle spacer for the [Chameleon Ultra](https://github.com/RfidResearchGroup/ChameleonUltra) RFID
emulator that makes the device 0.5 mm thinner, and, with thinner screw heads, about 1 mm thinner in all.

![The spacer's main-board face over the components it clears](docs/clearance-map.png)

## How the device stacks, and where the 0.5 mm comes from

The Chameleon Ultra is two boards with a printed spacer between them:

- the **main board**, whose inner face carries the USB-C socket, the two buttons and the 302020 LiPo cell; four brass
  threaded posts stand 2.0 mm proud of it;
- the **spacer**, 3.6 mm thick on the original, a frame around the cell;
- the **antenna board** (the 125 kHz coil), which rests on the spacer. Four M1.4 screws pass through it into the posts.

The posts stop short of the antenna board, so the spacer alone sets the gap between the boards. The tallest part in
that gap is the USB-C socket, 3.0 mm (measured). This spacer is **3.1 mm**: 0.1 mm over the socket, 0.4 mm over the
2.7 mm cell.

## Fitting it

| Part | Original | With this spacer |
|---|---|---|
| Spacer | 3.6 mm | 3.1 mm |
| Screws | M1.4 × 5.5, 1.0 mm head | M1.4 × 5, wafer head 0.5 mm or less, 2.4 mm across or more |
| Stack, board faces to board faces | 5.6 mm | 5.1 mm |

- **Screw length.** The stack the screw passes through is the antenna board (1.0), the gap (3.1) and the post standing
  in the main board (1.0): 5.1 mm. A 5 mm screw ends 0.1 mm inside the main board's outer face, as the original 5.5 mm
  screw does in the original 5.6 mm stack. The original screws are 0.4 mm too long here and would push on the main
  board's front overlay. Use machine screws (M1.4 × 0.3): the posts are threaded.
- **Screw heads.** The screw holes in the antenna board are 1.8 mm, on 3.0 mm pads, so a head narrower than about
  2.4 mm grips very little. Wafer (ultra-thin pan) heads come 0.45–0.55 mm high at M1.4, mostly with cross drives.
- **The screws carry the antenna.** The two posts at the far end from the USB-C socket connect the antenna board's
  coil to the main board (schematic page 2: `P_LF_ANT_DRV`, `P_LF_ANT_RAW`); the two at the USB-C end carry nothing.
  The screw heads must bear on the antenna board's pads. Do not countersink the two far holes: a countersink cuts
  into the plated barrel and its pad, and one of the coil's traces reaches its pad on the outer face. The spacer takes
  the screws' clamping force, so a material that creeps (PLA, warm) can loosen that contact over time.
- **Buttons.** The switches' stems pass through the antenna board; with a gap 0.5 mm smaller they stand 0.5 mm further
  proud of it.

## Printing it

`out/spacer-print.stl` is laid with the flat face (the one under the antenna board) on the bed, so every relief faces
up and nothing needs supports. PETG or stiffer; fine layers (0.12 mm) suit the 1.1 mm roofs over the switches. Sand
both faces flat if the bed leaves them uneven. Every relief is cut from one face and every corner inside is 0.6 mm
round or more, so the same part can be milled in one setup from a plastic sheet. Keep it non-metallic: a metal frame
sits between the two coils and needs ferrite shielding on the high-frequency side.

## The lanyard tab

The slotted tab past the far end copies the original's in spirit and is a placeholder; its shape will change.

## Building and checking

```sh
make            # out/spacer.stl, out/spacer-print.stl, docs/clearance-map.png
make check      # the spacer against the boards; non-zero exit on any failure
make selftest   # plants seven faults and expects the check to catch each
make keepouts   # re-read board/keepouts.json from the Gerbers
```

Needs [OpenSCAD](https://openscad.org) (2026 snapshots or 2021.01), [uv](https://docs.astral.sh/uv/) and
`rsvg-convert`. `tools/check.py` slices the part OpenSCAD builds and tests it against the boards' data:

| Row | Passes when |
|---|---|
| contact | no part of the spacer's main-board face lands on a component pad (each grown 0.25 mm) |
| posts | each post clears its hole, and the screw clears the hole above it, by 0.2 mm or more |
| usb | the notch clears the socket's body by 0.2 mm; the socket clears the antenna board by 0.1 mm |
| battery | a 20 × 20 mm cell, grown 0.2 mm a side, fits the window |
| posts_short | the posts stop 0.5 mm or more under the antenna board, so the spacer sets the gap |
| screw | the screw's tip stays inside the main board, with 2.5 mm or more of thread engaged |
| roof | every relief leaves 0.8 mm or more above it |
| outline | the part stays within the board outline but for the lanyard tab |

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

## Licence and sources

GPL-3.0 (`LICENSE`), as the Chameleon Ultra's hardware is. `board/` holds RfidResearchGroup's published Gerbers and
schematic for the Ultra, V1.0, unchanged
([hardware/ultra](https://github.com/RfidResearchGroup/ChameleonUltra/tree/main/hardware/ultra), GPL-3.0). The
spacer is drawn from those files and from measurements of a unit; community frames (such as the "ChameleonUltra
Keyring" frame on Printables) were looked at for comparison, and none of their geometry is used.
