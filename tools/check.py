"""Check the built spacer against the boards. Exits non-zero on any failure.

It reads the part as OpenSCAD builds it, not the numbers it was built from, and compares it with the boards' data in
board/keepouts.json (from the published Gerbers) and with the measured sizes that spacer.scad echoes. Each thing the part must
make room for is a space of its own size and height, at its own place; no point of the part's surface may lie in it.

  boards       nothing of the part stands in either board's place, or nearer than 0.15 mm to its edge, and each board rests on
               flat ground beside all four posts, the two faces as far apart as spacer.scad takes them to be
  contact      nothing touches a component on the main board: 1.0 mm of height over each pad cluster (grown 0.25 mm a side) and
               over the body between them, 2.0 mm over the switches
  posts        each post, and the screw above it, passes its hole with 0.2 mm or more to spare, all the way through
  buttons      each switch's stem passes, with 0.2 mm or more to spare
  usb          the notch clears the socket's body by 0.2 mm or more over its whole height, and the socket clears the antenna
               board by 0.1 mm or more
  battery      a 20 x 20 mm cell, grown 0.2 mm a side, fits the window over the whole height
  posts_short  the posts stop 0.5 mm or more below the antenna board, so the spacer, not the posts, sets the gap
  screw        the screw's tip stays inside the main board (not through its outer face), with 2.5 mm or more of thread
               in the post
  outline      the part stays within the board's outline (grown 0.05 mm) but for the lanyard end
  whole        the two rails beside the cell, the bridge behind the socket, the bar at the far end and the end itself are there
  end          where the end is thickened its faces lie flush with both boards' outer faces on both sides of the hole and nothing
               stands proud of them, and the lanyard hole is open from one to the other with material all round it
  wall         no wall or roof is thinner than 0.8 mm (two 0.4 mm lines), whichever way it lies (tools/walls.py)
  mesh         the part is one closed piece, as written and as a slicer reads it (tools/mesh_check.py)
  files        out/spacer.stl and out/spacer.3mf are this part, and out/spacer-print.stl is this part turned over (not mirrored)

Run:   uv run --python 3.12 --with scipy==1.18.1 python tools/check.py [-D NAME=VALUE ...]
Self-test (plants faults and expects each to fail):  ... python tools/check.py --selftest
"""

import json
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import mesh_check  # noqa: E402
import walls  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCAD = ROOT / "spacer.scad"
KEEP = json.loads((ROOT / "board" / "keepouts.json").read_text())

# The boards, which the part cannot change
OUTLINE = [KEEP["outline_main"][k] for k in ("x0", "y0", "x1", "y1")]
BOARD_R = 5.8          # mm: the outline's corners (GERBER)
STEMS = [(-7.8, -10.2), (7.8, -10.2)]   # the switches' centers (GERBER: the middle of each one's four pads)
SWITCH = (4.6, 7.5)    # a switch over its four pads (GERBER)
SC70 = (0, -36.07, 2.7, 1.7)   # the far end's six-legged part over its two rows of pads: its middle and size (GERBER)
STEM_D = 2.2           # the antenna board's hole for a stem, so no stem is wider (GERBER)
SWITCH_H = 2.0         # ESTIMATE: the switch bodies' height
PART_H = 1.0           # the tallest of the other parts by its footprint, an SC-70-6 (DATASHEET)
SCREW_D = 1.6          # the likely thread, M1.6 (an M1.4 does not hold in the posts)

# Room to leave, mm
PAD_GROW = 0.25        # around each pad: solder fillets and the part's body overhang (estimate)
POST_CLEAR = 0.2
STEM_CLEAR = 0.2
USB_BODY_CLEAR = 0.2
USB_TOP_CLEAR = 0.1
BATTERY_GROW = 0.2
POST_TOP_CLEAR = 0.5
BOARD_EDGE_CLEAR = 0.15   # the raised end must not touch a board's edge (its design value is LIP_CLEAR, 0.2)
SCREW_TIP_MARGIN = 0.05
SCREW_MIN_THREAD = 2.5
OUTLINE_GROW = 0.05
MIN_PRINT_WALL = 0.8
THIN_SPOT = 1.5        # mm2, both sides together: the raised end runs out into the band at four tips, each a ridge of about
                       # 1.2 mm2 and no more than 0.25 mm high, which prints as part of the surface it stands on
SAME = 0.02            # a face this close to where it should be is there
SEAT = 4.0             # mm2 of flat ground beside each post, for each board to rest on
FLUSH = 7.0            # mm2 of flat face on each side of the end, to the left of the hole and to the right


# --- Building and measuring. --------------------------------------------------------------------------------------------

def openscad(defines, out, scad=SCAD):
    args = ["openscad", "-o", str(out)] + (["--export-format", "binstl"] if out.suffix == ".stl" else [])
    for d in defines:
        args += ["-D", d]
    r = subprocess.run(args + [str(scad)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"openscad failed ({r.returncode}): {' '.join(args[1:])}\n{r.stderr}{r.stdout}")
    return r.stderr


def build(defines=(), scad=SCAD):
    """The numbers spacer.scad echoes, and the triangles of the part it builds."""
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "part.stl"
        log = openscad(defines, out, scad)
        tris = mesh_check.read_stl(out)
    m = re.search(r'ECHO: "CHECK ([^"]+)"', log)
    if not m:
        raise SystemExit("spacer.scad did not echo its CHECK line")
    return {k: float(v) for k, v in (kv.split("=") for kv in m.group(1).split())}, tris


def solid_at(tris, points):
    """Whether each point is inside the part: a line straight up from it crosses the surface an odd number of times."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    keep = np.abs(det) > 1e-12
    a, b, c, det = a[keep], b[keep], c[keep], det[keep]
    out = []
    for x, y, z in np.asarray(points, float) + (1.3e-4, 1.7e-4, 0):          # off the corners and edges of the mesh
        u = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (y - a[:, 1])) / det
        v = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (x - a[:, 0]) * (b[:, 1] - a[:, 1])) / det
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        out.append((a[hit, 2] + u[hit] * (b - a)[hit, 2] + v[hit] * (c - a)[hit, 2] > z).sum() % 2 == 1)
    return np.array(out)


class Space:
    """A room the part must leave empty: a rounded rectangle or a circle in plan, from z0 up to z1."""
    def __init__(self, name, x0, y0, x1, y1, z0, z1, r=0.0):
        self.name, self.low, self.high, self.z, self.r = name, np.array([x0, y0]), np.array([x1, y1]), (z0, z1), r

    @classmethod
    def round(cls, name, x, y, d, z0, z1):
        return cls(name, x - d / 2, y - d / 2, x + d / 2, y + d / 2, z0, z1, d / 2)

    def plan(self, xy):
        """How far each point lies outside it in plan; negative inside."""
        mid, half = (self.low + self.high) / 2, (self.high - self.low) / 2 - self.r
        d = np.abs(xy - mid) - half
        return np.linalg.norm(np.maximum(d, 0), axis=1) + np.minimum(d.max(1), 0) - self.r

    def intrusion(self, tris, pts):
        """What of the part is in it: the first point found, or None."""
        inside = (pts[:, 2] > self.z[0]) & (pts[:, 2] < self.z[1])
        inside[inside] = self.plan(pts[inside, :2]) < 0
        if inside.any():
            return pts[inside][0]
        middle = np.array([*(self.low + self.high) / 2, sum(self.z) / 2])
        return middle if solid_at(tris, [middle])[0] else None


def spaces(p):
    """Everything the part must make room for, by the row that names it. Each space that opens on a board's face starts a
    little inside the board, so that a face of the part lying across it is found."""
    gap, below = p["GAP"], -0.5
    x0, y0, x1, y1 = OUTLINE
    e = BOARD_EDGE_CLEAR
    rows = {"boards": [Space(n, x0 - e, y0 - e, x1 + e, y1 + 1, *z, BOARD_R + e)
                       for n, z in (("the main board's place", (-p["BOARD_T"] - 1, -SAME)),
                                    ("the antenna board's place", (gap + SAME, gap + p["BOARD_T"] + 1)))]}
    g = PAD_GROW
    bodies = [(f"the switch at ({x}, {y})", x, y, *SWITCH, SWITCH_H) for x, y in STEMS] + [("the far end's six-legged part", *SC70, PART_H)]
    rows["contact"] = [Space(n, x - w / 2 - g, y - h / 2 - g, x + w / 2 + g, y + h / 2 + g, below, top - SAME) for n, x, y, w, h, top in bodies]
    for c in KEEP["inner_face_pad_clusters"]:
        rows["contact"].append(Space(f"the component at ({(c['x0'] + c['x1']) / 2:.1f}, {(c['y0'] + c['y1']) / 2:.1f})",
                                     c["x0"] - g, c["y0"] - g, c["x1"] + g, c["y1"] + g, below, PART_H - SAME))
    rows["posts"] = [s for h in KEEP["post_holes"] for s in (
        Space.round(f"the post at ({h['x']:.1f}, {h['y']:.1f})", h["x"], h["y"], p["POST_D"] + 2 * POST_CLEAR, below, p["POST_H"]),
        Space.round(f"the screw at ({h['x']:.1f}, {h['y']:.1f})", h["x"], h["y"], SCREW_D + 2 * POST_CLEAR, p["POST_H"], gap + 0.5))]
    rows["buttons"] = [Space.round(f"the stem at ({x}, {y})", x, y, STEM_D + 2 * STEM_CLEAR, below, gap + 0.5) for x, y in STEMS]
    w = p["USB_W"] / 2 + USB_BODY_CLEAR
    rows["usb"] = [Space("the socket", p["USB_X"] - w, -p["USB_D"] - USB_BODY_CLEAR, p["USB_X"] + w, 0.5, below, gap + 0.5)]
    w, top = p["BATTERY_X"] / 2 + BATTERY_GROW, p["WINDOW_Y0"] - 0.3
    rows["battery"] = [Space("the cell", -w, top - p["BATTERY_Y"] - 2 * BATTERY_GROW, w, top, below, gap + 0.5)]
    return rows


def flat_area(tris, z, up, near=lambda xy: np.full(len(xy), True)):
    """The area of the part's level faces at height z, facing up or down, whose middles are near."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) / 2
    area = np.linalg.norm(n, axis=1)
    level = (np.abs(tris[:, :, 2] - z).max(1) < SAME) & ((n[:, 2] if up else -n[:, 2]) > 0.999 * area)
    # level faces are few and large, so each counts by its points, not by its middle
    pts, _, share = walls.sample(tris[level], 0.2) if level.any() else (np.empty((0, 3)), None, np.empty(0))
    return share[near(pts[:, :2])].sum()


def read_3mf(path):
    """The triangles of a 3MF file with one object in it."""
    with zipfile.ZipFile(path) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".model"))).decode()
    number = lambda tag, *names: np.array([[re.search(rf'\b{n}="([^"]+)"', t).group(1) for n in names]
                                           for t in re.findall(rf"<{tag}\b[^>]*>", text)], dtype=float)
    return number("vertex", "x", "y", "z")[number("triangle", "v1", "v2", "v3").astype(int)]


def same_shape(a, b):
    """Whether two meshes are one shape at one place: the same corners, box and volume, whatever order they are written in."""
    box = lambda t: np.concatenate([t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)])
    volume = lambda t: np.einsum("ij,ij->", t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
    corners = lambda x, y: cKDTree(y.reshape(-1, 3)).query(x.reshape(-1, 3))[0].max()
    return bool(np.abs(box(a) - box(b)).max() < SAME and abs(volume(a) - volume(b)) < 0.1 and max(corners(a, b), corners(b, a)) < SAME)


# --- The rows. ----------------------------------------------------------------------------------------------------------

def rows(defines=(), scad=SCAD, thin_walls=True):
    """Every row: (name, passes, detail). Looking for thin walls takes the longest, so it can be left out."""
    p, tris = build(defines, scad)
    pts, _, _ = walls.sample(tris, 0.15)
    gap, thick, out = p["GAP"], p["BOARD_T"], []

    def row(name, faults, right):
        out.append((name, not faults, "; ".join(faults) or right))

    def found(places):
        hits = [(s.name, s.intrusion(tris, pts)) for s in places]
        return [f"the part is in {n}, at ({at[0]:.1f}, {at[1]:.1f}, {at[2]:.2f})" for n, at in hits if at is not None]

    room = spaces(p)
    poor = []
    for h in KEEP["post_holes"]:
        beside = lambda xy: np.linalg.norm(xy - (h["x"], h["y"]), axis=1) < 4.5
        poor += [f"{a:.1f} mm2 of flat ground for the {board} board beside the post at ({h['x']:.1f}, {h['y']:.1f}), wants {SEAT:g}"
                 for board, z, up in (("main", 0.0, False), ("antenna", gap, True)) if (a := flat_area(tris, z, up, beside)) < SEAT]
    row("boards", found(room["boards"]) + poor, f"both lie flat, {gap:g} mm apart")
    row("contact", found(room["contact"]), f"clear of all {len(KEEP['inner_face_pad_clusters'])} pad clusters and the bodies between them")
    row("posts", found(room["posts"]), f"{POST_CLEAR} mm or more round each post and screw")
    row("buttons", found(room["buttons"]), f"{STEM_CLEAR} mm or more round each stem")
    over = gap - p["USB_H"]
    row("usb", found(room["usb"]) + ([f"{over:.2f} mm over the socket, wants {USB_TOP_CLEAR}"] if over < USB_TOP_CLEAR - 1e-6 else []),
        f"{USB_BODY_CLEAR} mm or more round the socket, {over:.2f} over it")
    row("battery", found(room["battery"]) + ([f"a {p['BATTERY_Z']} mm cell in a {gap:g} mm gap"] if p["BATTERY_Z"] >= gap else []),
        f"the cell fits, {gap - p['BATTERY_Z']:.2f} mm over it")

    short = gap - p["POST_H"]
    row("posts_short", [f"the posts stop {short:.2f} mm under the antenna board, wants {POST_TOP_CLEAR}"] if short < POST_TOP_CLEAR - 1e-6 else [],
        f"the posts stop {short:.2f} mm under the antenna board")
    tip, thread = 2 * thick + gap - p["SCREW_L"], p["SCREW_L"] - thick - short
    row("screw", ([f"the tip is {tip:.2f} mm inside the main board's outer face, wants {SCREW_TIP_MARGIN}"] if tip < SCREW_TIP_MARGIN - 1e-6 else [])
        + ([f"{thread:.2f} mm of thread in the post and board, wants {SCREW_MIN_THREAD}"] if thread < SCREW_MIN_THREAD - 1e-6 else []),
        f"tip {tip:.2f} mm inside the main board's outer face, {thread:.2f} mm of thread")

    x0, y0, x1, y1 = OUTLINE
    board = Space("", x0, y0, x1, y1, 0, 0, BOARD_R)
    at_end = pts[:, 1] < y0 + BOARD_R                        # there the outline leaves the board's corners for the end's round
    stray = np.where(at_end, (np.abs(pts[:, 0]) > x1 + OUTLINE_GROW) | (pts[:, 1] < y0 - p["END"] - OUTLINE_GROW),
                     board.plan(pts[:, :2]) > OUTLINE_GROW)
    row("outline", [f"the part stands out at ({pts[stray][0][0]:.1f}, {pts[stray][0][1]:.1f}, {pts[stray][0][2]:.1f})"] if stray.any() else [],
        "within the boards' outline but for the end")

    middle = gap / 2
    there = {"a rail beside the cell": [(s * 11.6, y, middle) for s in (-1, 1) for y in range(-34, -14, 2)],
             "the bridge behind the socket": [(x, -10.5, gap - 0.4) for x in (-3, 0, 3)],
             "the bar at the far end": [(x, y, gap - 0.4) for x in (-5, 0, 5) for y in (-37, -39)]}
    if p["END"]:
        there["the end"] = [(x, y0 - 0.6, middle) for x in (-8, -4, 0, 4, 8)] + [(x, y0 - p["END"] + 2, middle) for x in (-4, 0, 4)]
    if p["LIP"]:
        there["the raised end"] = [(x, y0 - 1.5, z) for x in (-5, 5) for z in (0.15 - thick, gap + thick - 0.15)]
    gone = [(n, at) for n, places in there.items() for at, ok in zip(places, solid_at(tris, places)) if not ok]
    row("whole", [f"{n} is cut through at ({x:.1f}, {y:.1f}, {z:.1f})" for n, (x, y, z) in gone], "both rails, the bridge, the bar and the end")

    if p["LIP"]:
        areas, faults = [], []
        for n, z, up in (("antenna", gap + thick, True), ("main", -thick, False)):
            for side, sign in (("left", -1), ("right", 1)):
                areas.append(flat_area(tris, z, up, lambda xy: (xy[:, 1] < y0) & (xy[:, 0] * sign > 0)))
                if areas[-1] < FLUSH:
                    faults.append(f"{areas[-1]:.1f} mm2 of the end's {side} side is flush with the {n} board's outer face, wants {FLUSH:g}")
        low, high = tris[:, :, 2].min(), tris[:, :, 2].max()
        if low < -thick - SAME or high > gap + thick + SAME:
            faults.append(f"the part runs from {low:.2f} to {high:.2f}, past the boards' outer faces at {-thick:g} and {gap + thick:g}")
        faults += found([Space.round("the lanyard hole", 0, p["HOLE_Y"], p["HOLE_D"] - 0.05, -thick - 1, gap + thick + 1)])
        turn = np.radians(np.arange(0, 360, 5))
        for z in np.linspace(-thick / 2, gap + thick / 2, 18):   # a slot from the hole to the seam would leave the ring open
            ring = np.column_stack([(p["HOLE_D"] / 2 + 0.6) * np.cos(turn), p["HOLE_Y"] + (p["HOLE_D"] / 2 + 0.6) * np.sin(turn), np.full(72, z)])
            if not solid_at(tris, ring).all():
                faults.append(f"no whole ring of material round the lanyard hole at height {z:.2f}")
        row("end", faults, f"flush with both boards ({min(areas):.0f} mm2 or more on each side), its hole open and ringed")

    if thin_walls:
        row("wall", walls.faults(tris, MIN_PRINT_WALL, spot=THIN_SPOT), f"no wall or roof under {MIN_PRINT_WALL} mm")
    row("mesh", mesh_check.check_tris(tris), "one closed piece")

    if not defines and scad == SCAD:
        turned = tris * (-1, 1, -1)                          # about its long axis; two signs change, so it is not mirrored
        turned = turned - (0, 0, turned[:, :, 2].min())
        faults = []
        for name, read, want in (("spacer.stl", mesh_check.read_stl, tris), ("spacer.3mf", read_3mf, tris),
                                 ("spacer-print.stl", mesh_check.read_stl, turned)):
            path = ROOT / "out" / name
            if not path.exists() or not same_shape(read(path), want):
                faults.append(f"out/{name} is missing, or not the part spacer.scad builds here: make -B out/{name}")
        row("files", faults, "out/spacer.stl and out/spacer.3mf are this part, out/spacer-print.stl the same turned over")
    return out


# --- The self-test. -----------------------------------------------------------------------------------------------------

def add(shape):
    return [("            band();\n", f"            band(); {shape}\n")]


def cut(shape):
    return [("        hole_chamfers();\n", f"        hole_chamfers(); {shape}\n")]


def around(shape):
    return [("module spacer() {", f"module spacer() {{ {shape} }}\nmodule spacer0() {{")]


PLANTED = [   # what is wrong with the part, the row that must say so, the numbers changed, the changes to the drawing
    ("the socket would touch the antenna board", "usb", ["GAP=3.0"], []),
    ("the notch touches the back of the socket", "usb", ["USB_NOTCH_DEPTH=7.4"], []),
    ("a shelf inside the USB-C notch", "usb", [], add("translate([-6, -8.5, 1.75]) cube([12, 4, 1.2]);")),
    ("no relief over the switches", "contact", ["SWITCH_POCKET_DEPTH=0"], []),
    ("too shallow a relief over the switches", "contact", ["SWITCH_POCKET_DEPTH=1.5"], []),
    ("too shallow a relief behind the socket", "contact", ["BRIDGE_RELIEF_DEPTH=0.5"], []),
    ("too shallow a relief beside the ears", "contact", ["FRONT_PADS_DEPTH=0.5"], []),
    ("too shallow a relief at the far end", "contact", ["FAR_RELIEF_DEPTH=0.5"], []),
    ("a block in a switch's body, between its pads", "contact", [], add("translate([9.4, -12, 0.2]) cube([1, 3.6, 2.5]);")),
    ("a rib through the six-legged part, between its pads", "contact", [], add("translate([-0.3, -38, 0]) cube([0.6, 4, 2]);")),
    ("one rail cut through", "whole", [], cut("translate([-14, -26, -1]) cube([4, 2, 6]);")),
    ("a relief that goes right through the bridge", "whole", ["BRIDGE_RELIEF_DEPTH=4"], []),
    ("a relief that goes right through the far bar", "whole", ["FAR_RELIEF_DEPTH=4"], []),
    ("the part mirrored", "contact", [], around("mirror([1, 0, 0]) spacer0();")),
    ("post holes that grip", "posts", ["POST_HOLE_D=2.6"], []),
    ("a post hole blocked halfway up", "posts", [], add("translate([POSTS[0][0], POSTS[0][1], 1.7]) cylinder(d = 3.6, h = 1.2);")),
    ("posts nearly as tall as the gap", "posts_short", ["POST_H=2.7"], []),
    ("the original screw, through the main board", "screw", ["SCREW_L=5.5"], []),
    ("a screw too short to hold", "screw", ["SCREW_L=4.5"], []),
    ("stem holes too small", "buttons", ["STEM_HOLE_D=2.4"], []),
    ("stem holes a millimeter off", "buttons", [], [("for (b = BUTTONS) translate(b) circle(d = STEM_HOLE_D);",
                                                    "for (b = BUTTONS) translate([b[0], b[1] - 1]) circle(d = STEM_HOLE_D);")]),
    ("a window too narrow for the cell", "battery", ["WINDOW_X=9.8"], []),
    ("a low shelf in the window", "battery", [], add("translate([-11, -30, 0.3]) cube([5, 8, 0.9]);")),
    ("a wall outside the board's edge", "outline", ["BOARD_W=25.5"], []),
    ("a low flange on one side", "outline", [], around("translate([11, -30, 0]) cube([2.6, 14, 1.2]); spacer0();")),
    ("the raised end against the boards' edges", "boards", ["LIP_CLEAR=0"], []),
    ("the raised end set for a shorter board", "boards", ["BOARD_L=39.4"], []),
    ("a step under the antenna board's far edge", "boards", [], add("translate([-5, -40.45, 3.0]) cube([10, 2.5, 0.5]);")),
    ("the band between the boards 0.1 thinner", "boards", [], [("module band() {", "module band() { scale([1, 1, 3.0 / 3.1])")]),
    ("the antenna board's seat low but for one spot", "boards", [], cut(
        "difference() { translate([-13, -34.9, 2.85]) cube([26, 36, 2]); translate([-12.2, -34, 2]) cube([1.2, 2, 3]); }")),
    ("the USB-C end cut off", "boards", [], cut("translate([-20, -14.5, -5]) cube([40, 20, 15]);")),
    ("the raised end 0.3 short of both boards' faces", "end", [],
     [("GAP + LIP_ABOVE * sv", "GAP + (LIP_ABOVE - 0.3) * sv"), ("-LIP_BELOW * sv", "-(LIP_BELOW - 0.3) * sv")]),
    ("a pip standing proud of the end", "end", [], around("translate([5, -43, 4]) cylinder(d = 1.5, h = 2); spacer0();")),
    ("the raised end gone on one side", "whole", [], cut("translate([3, -50, 3.1]) cube([12, 9, 3]);")),
    ("a slot from the lanyard hole to the outside", "end", [], cut("translate([-0.5, -50, 2.0]) cube([1, 7.5, 0.9]);")),
    ("the lanyard hole plugged halfway", "end", [], add("translate([0, -42.9, 1.0]) cylinder(d = 3, h = 1.2);")),
    ("the lanyard hole broken into the seam", "end", ["HOLE_GAP=0.3"], []),
    ("a relief nearly through the part", "wall", ["FAR_RELIEF_DEPTH=2.5"], []),
    ("a switch's relief cut 0.9 too deep", "wall", [], [("if (SWITCH_POCKET_DEPTH > z) for", "if (SWITCH_POCKET_DEPTH + 0.9 > z) for"),
                                                       ("for (d = [SWITCH_POCKET_DEPTH,", "for (d = [SWITCH_POCKET_DEPTH, SWITCH_POCKET_DEPTH + 0.9,")]),
    ("0.15 mm between a post's hole and its switch's relief", "wall", ["OPEN_THIN_WALLS=false"], []),
    ("the window cut through both sides, a part in two", "mesh", ["WINDOW_X=12.2"], []),
]
RIGHT = [["GAP=3.2"], ["GAP=3.6", "SCREW_L=5.5"], ["HOLE_D=3"], ["TAB_LEN=8"], ["TAB=false"], ["LIP=false"], ["WINDOW_R=1"], ["$fa=5"]]


def selftest():
    source = SCAD.read_text()
    with tempfile.TemporaryDirectory() as td, ThreadPoolExecutor(6) as pool:
        def failing(job):
            i, (_, expect, defines, changes) = job
            text = source
            for old, new in changes:
                if old not in text:
                    raise SystemExit(f"the self-test no longer finds its place in spacer.scad: {old}")
                text = text.replace(old, new)
            path = pathlib.Path(td) / f"planted{i}.scad"
            path.write_text(text)
            return [n for n, ok, _ in rows(defines, path, thin_walls=expect == "wall") if not ok]

        planted = pool.map(failing, enumerate(PLANTED))
        right = pool.map(lambda d: [f"{n} ({why})" for n, ok, why in rows(d) if not ok], [[], *RIGHT])
        wrong = 0
        for (label, expect, _, _), found in zip(PLANTED, planted):
            wrong += expect not in found
            print(f"  {'caught' if expect in found else 'MISSED'}  {expect:12s} {label}")
        for defines, found in zip([[], *RIGHT], right):
            wrong += bool(found)
            print(f"  {'WRONG ' if found else 'passes'}  {' '.join(f'-D {d}' for d in defines) or 'the part as it is'}" + (f": {'; '.join(found)}" if found else ""))
    print(f"self-test: {len(PLANTED)} planted faults, {len(RIGHT) + 1} right parts, {wrong} wrong")
    return wrong == 0


def main(argv):
    if "--selftest" in argv:
        return 0 if selftest() else 1
    rs = rows([argv[i + 1] for i, a in enumerate(argv) if a == "-D"])
    for name, ok, detail in rs:
        print(f"  {'PASS' if ok else 'FAIL'}  {name:12s} {detail}")
    bad = [n for n, ok, _ in rs if not ok]
    print(f"check: {len(rs) - len(bad)}/{len(rs)} pass" + (f"; failing: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
