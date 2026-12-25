"""Check the built spacer against the boards. Exits non-zero on any failure.

It slices the part as OpenSCAD builds it (not a second drawing of it) and compares each slice with the
board data in board/keepouts.json (from the published Gerbers) and the stack's numbers, which spacer.scad
echoes:

  contact      no part of the face on the main board lands on a component pad (each pad grown 0.25 mm)
  posts        each post (and the screw above it) passes its hole with 0.2 mm or more to spare
  usb          the USB-C notch clears the socket's body by 0.2 mm or more, and the socket clears the
               antenna board by 0.1 mm or more
  battery      a 20 x 20 mm cell, grown 0.2 mm a side, fits the window at mid-height
  posts_short  the posts stop 0.5 mm or more below the antenna board, so the spacer, not the posts, sets the gap
  screw        the screw's tip stays inside the main board (not through its outer face), with 2.5 mm or more of thread
               in the post
  roof         every relief leaves 0.8 mm or more of material above it
  wall         between the boards, no wall in plan is narrower than 0.8 mm (two 0.4 mm lines) over more than 0.8 mm of
               its length: at the main-board face, mid-height and the antenna face. A corner is not a wall: what it
               loses to the same test is shorter than that unless it is sharper than about 50 degrees
  mesh         the exported mesh is closed and clean once vertices within 10 um are merged (as a slicer does):
               every edge is shared by exactly two faces, and no face collapses
  outline      the part stays within the board's outline (grown 0.05 mm) but for the lanyard tab
  lip          where the end is thickened, its faces sit flush with both boards' outer faces, it stays 0.15 mm or
               more off the boards' edges at both levels, nothing stands over 0.3 mm proud where the end is narrower
               than 0.8 mm in plan, and material rings the
               lanyard hole at both levels (no slot from the hole to the seam)

Run:   uv run --python 3.12 --with shapely==2.1.2 python tools/check.py [-D NAME=VALUE ...]
Self-test (plants faults and expects each to fail):  ... python tools/check.py --selftest
"""

import json
import math
import pathlib
import re
import subprocess
import sys
import tempfile
import warnings

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCAD = ROOT / "spacer.scad"
KEEP = json.loads((ROOT / "board" / "keepouts.json").read_text())

PAD_GROW = 0.25        # mm around each pad: solder fillets and the part's body overhang (estimate)
POST_CLEAR = 0.2
USB_BODY_CLEAR = 0.2
USB_TOP_CLEAR = 0.1
BATTERY_GROW = 0.2
POST_TOP_CLEAR = 0.5
SCREW_TIP_MARGIN = 0.05
SCREW_MIN_THREAD = 2.5
MIN_ROOF = 0.8
OUTLINE_GROW = 0.05
SCREW_D = 1.6          # mm: the likely thread, M1.6 (an M1.4 does not hold in the posts)
LIP_EDGE_CLEAR = 0.15  # mm: the raised end must not touch a board's edge (its design value is LIP_CLEAR, 0.2)
MIN_PRINT_WALL = 0.8   # mm: two 0.4 mm lines; judged here, not taken from the part's own LIP_MIN
RAISED_LOW = 0.3       # mm: a raised part lower than this (1.5 layers) over thin ground is a bump, not a wall


def openscad(defines, out, slice_):
    args = ["openscad", "-o", str(out), "-D", f"SLICE={slice_}"]
    for d in defines:
        args += ["-D", d]
    r = subprocess.run(args + [str(SCAD)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"openscad failed ({r.returncode}): {' '.join(args[1:])}\n{r.stderr}{r.stdout}")
    return r.stderr


def svg_polygons(path):
    """OpenSCAD's 2D SVG: one <path> with absolute M/L/z rings; y is flipped (SVG down = model -y)."""
    text = path.read_text()
    rings = []
    for d in re.findall(r'd="([^"]+)"', text):
        for ring in re.split(r"[zZ]", d):
            pts = [(float(x), -float(y)) for x, y in re.findall(r"(-?[\d.]+)[ ,](-?[\d.]+)", ring)]
            if len(pts) >= 3:
                rings.append(Polygon(pts).buffer(0))
    # even-odd fill: rings nest; XOR them
    shape = Polygon()
    for r in rings:
        shape = shape.symmetric_difference(r)
    return shape


def build(defines):
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        log = openscad(defines, td / "solid.stl", 0)
        mesh_edges = edge_use(td / "solid.stl")
        slices = {}
        for n, name in [(1, "bottom"), (2, "mid"), (3, "top"), (4, "lip_above"), (5, "lip_below"),
                        (6, "low_above"), (7, "low_below")]:
            openscad(defines, td / f"{name}.svg", n)
            slices[name] = svg_polygons(td / f"{name}.svg")
    m = re.search(r'ECHO: "CHECK ([^"]+)"', log)
    if not m:
        raise SystemExit("spacer.scad did not echo its CHECK line")
    nums = {k: float(v) for k, v in (kv.split("=") for kv in m.group(1).split())}
    nums["_bad_edges"] = mesh_edges
    return nums, slices


def edge_use(stl, digits=5):
    """Edges not shared by exactly two faces, once vertices closer than 10 um are merged, as a slicer merges them
    (exact coordinates hide near-duplicate vertices that booleans leave where two cuts meet). A face that collapses
    in the merge counts as one bad edge."""
    from collections import Counter
    verts = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", stl.read_text())
    key = lambda v: tuple(round(float(x), digits) + 0.0 for x in v)
    use, collapsed = Counter(), 0
    for i in range(0, len(verts) - 2, 3):
        a, b, c = key(verts[i]), key(verts[i + 1]), key(verts[i + 2])
        if len({a, b, c}) < 3:
            collapsed += 1
            continue
        for e in ((a, b), (b, c), (c, a)):
            use[tuple(sorted(e))] += 1
    return sum(1 for n in use.values() if n != 2) + collapsed


def rows(defines):
    p, s = build(defines)
    out = []

    def row(name, ok, detail):
        out.append((name, bool(ok), detail))

    # contact: pads under the main-board face
    pads = [box(c["x0"], c["y0"], c["x1"], c["y1"]).buffer(PAD_GROW, join_style=2) for c in KEEP["inner_face_pad_clusters"]]
    hits = [i for i, pad in enumerate(pads) if s["bottom"].intersection(pad).area > 1e-4]
    row("contact", not hits, f"{len(pads)} pad clusters, {len(hits)} under the main-board face"
        + (f": clusters {hits}" if hits else ""))

    # posts: holes at every slice clear the post (bottom, up to its height) and the screw (above)
    worst = 99.0
    for h in KEEP["post_holes"]:
        c = Point(h["x"], h["y"])
        post = c.buffer(p["POST_D"] / 2)
        screw = c.buffer(SCREW_D / 2)
        for name, sh in s.items():
            body = post if name == "bottom" or (name == "mid" and p["GAP"] / 2 < p["POST_H"]) else screw
            gap = sh.distance(body) if not sh.intersects(body) else -sh.intersection(body).area
            worst = min(worst, gap)
    row("posts", worst >= POST_CLEAR - 1e-6, f"least clearance {worst:.2f} mm (need {POST_CLEAR})")

    # usb: notch vs body footprint, and height vs gap
    usb = box(p["USB_X"] - p["USB_W"] / 2, -p["USB_D"], p["USB_X"] + p["USB_W"] / 2, 0.5)
    d = min(sh.distance(usb) if not sh.intersects(usb) else -1.0 for sh in s.values())
    row("usb", d >= USB_BODY_CLEAR - 1e-6 and p["GAP"] - p["USB_H"] >= USB_TOP_CLEAR - 1e-6,
        f"notch clears the body by {d:.2f} mm (need {USB_BODY_CLEAR}); socket {p['USB_H']} under a {p['GAP']} gap "
        f"leaves {p['GAP'] - p['USB_H']:.2f} mm (need {USB_TOP_CLEAR})")

    # battery: a grown cell placed in the window, from its start
    y0 = p["WINDOW_Y0"] - 0.3
    cell = box(-p["BATTERY_X"] / 2 - BATTERY_GROW, y0 - p["BATTERY_Y"] - 2 * BATTERY_GROW, p["BATTERY_X"] / 2 + BATTERY_GROW, y0)
    over = s["mid"].intersection(cell).area
    row("battery", over < 1e-4 and p["BATTERY_Z"] < p["GAP"],
        f"{over:.3f} mm2 of spacer inside the grown cell; cell {p['BATTERY_Z']} tall in a {p['GAP']} gap")

    row("posts_short", p["GAP"] - p["POST_H"] >= POST_TOP_CLEAR - 1e-6,
        f"posts {p['POST_H']} tall stop {p['GAP'] - p['POST_H']:.2f} mm under the antenna board (need {POST_TOP_CLEAR})")

    stack = p["BOARD_T"] + p["GAP"] + p["BOARD_T"]
    thread = p["SCREW_L"] - p["BOARD_T"] - (p["GAP"] - p["POST_H"])
    row("screw", p["SCREW_L"] <= stack - SCREW_TIP_MARGIN + 1e-6 and thread >= SCREW_MIN_THREAD - 1e-6,
        f"{p['SCREW_L']} mm screw in a {stack:.2f} mm stack: tip {stack - p['SCREW_L']:.2f} mm inside the main board's outer "
        f"face (need {SCREW_TIP_MARGIN}), {thread:.2f} mm in the post and board (need {SCREW_MIN_THREAD})")

    # roof: every relief is cut up from the main-board face, so what is left above it is the gap less its depth
    depths = {k: v for k, v in p.items() if k.endswith("_DEPTH")}
    thin = {k: round(p["GAP"] - v, 2) for k, v in depths.items() if p["GAP"] - v < MIN_ROOF - 1e-6}
    row("roof", not thin, f"reliefs {', '.join(f'{k}={v}' for k, v in depths.items())}; thinnest roof "
        f"{min(p['GAP'] - v for v in depths.values()):.2f} mm (need {MIN_ROOF})" + (f"; too thin: {thin}" if thin else ""))

    # wall: what an opening by a printable wall takes away, in pieces; a piece longer than the wall is wide is a thin wall
    w = MIN_PRINT_WALL - 0.02
    thin_walls = []
    for k in ("bottom", "mid", "top"):
        lost = s[k].difference(s[k].buffer(-w / 2).buffer(w / 2))
        for g in getattr(lost, "geoms", [lost]):
            if g.area < 1e-3:
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                xs, ys = g.minimum_rotated_rectangle.exterior.coords.xy
            length = max(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1])) for i in range(len(xs) - 1))
            if length > MIN_PRINT_WALL:
                thin_walls.append(f"{k} ({g.centroid.x:.1f}, {g.centroid.y:.1f}) {length:.1f} mm long")
    row("wall", not thin_walls, f"{len(thin_walls)} walls under {MIN_PRINT_WALL} mm" + (f": {'; '.join(thin_walls[:6])}" if thin_walls else ""))

    row("mesh", p["_bad_edges"] == 0, f"{int(p['_bad_edges'])} edges not shared by exactly two faces")

    o = KEEP["outline_main"]
    allowed = box(o["x0"], o["y0"], o["x1"], o["y1"]).buffer(OUTLINE_GROW, join_style=2)
    allowed = unary_union([allowed, box(o["x0"] - 1, o["y0"] - p["TAB_LEN"] - 1, o["x1"] + 1, o["y0"] + 5.8)])
    out_area = s["top"].difference(allowed).area
    row("outline", out_area < 1e-4, f"{out_area:.3f} mm2 outside the board outline and the tab's band")
    if p.get("LIP", 0):
        board = box(-p["BOARD_W"] / 2 + p["BOARD_R"], -p["BOARD_L"] + p["BOARD_R"],
                    p["BOARD_W"] / 2 - p["BOARD_R"], -p["BOARD_R"]).buffer(p["BOARD_R"], resolution=64)
        flush = abs(p["LIP_ABOVE"] - p["BOARD_T"]) < 1e-6 and abs(p["LIP_BELOW"] - p["BOARD_T"]) < 1e-6
        edge = min(s[k].distance(board) if not s[k].intersects(board) else 0.0 for k in ("lip_above", "lip_below"))
        # Thin raised material: where the end, seen from above, is narrower than a printable wall, nothing may stand
        # more than RAISED_LOW proud of the band between the boards. (Judging each slice's own thinness flagged the
        # fade's slope, which a slice always crosses in a thin line, though no wall there is thin.)
        w = MIN_PRINT_WALL - 0.02
        plan = s["mid"].difference(board.buffer(p["LIP_CLEAR"] - 0.01))
        narrow = plan.difference(plan.buffer(-w / 2).buffer(w / 2))
        sliver = max(s[k].intersection(narrow).area for k in ("low_above", "low_below"))
        area = min(s[k].area for k in ("lip_above", "lip_below"))
        # the lanyard hole must be ringed by material at both levels (a keyhole slot to the seam leaves it open)
        ringed = min(sum(1 for g in getattr(s[k], "geoms", [s[k]]) for r in g.interiors if Polygon(r).centroid.y < -p["BOARD_L"])
                     for k in ("lip_above", "lip_below"))
        row("lip", flush and edge >= LIP_EDGE_CLEAR - 1e-6 and sliver < 0.01 and area > 1.0 and ringed >= 1,
            f"raised {p['LIP_ABOVE']} above and {p['LIP_BELOW']} below for {p['BOARD_T']} mm boards"
            f" ({'flush' if flush else 'NOT flush'}); {edge:.2f} mm off the boards' edges (need {LIP_EDGE_CLEAR});"
            f" raised over thin ground {sliver:.3f} mm2; {area:.1f} mm2 in section; hole ringed by material: {'yes' if ringed else 'NO'}")
    return out


def run(defines, quiet=False):
    rs = rows(defines)
    if not quiet:
        for name, ok, detail in rs:
            print(f"  {'PASS' if ok else 'FAIL'}  {name:12s} {detail}")
    return rs


PLANTED = [
    ("GAP=3.0", "usb"),                     # the socket would touch the antenna board
    ("SWITCH_POCKET_DEPTH=0", "contact"),   # the face lands on the switches' pads
    ("POST_HOLE_D=2.6", "posts"),           # the hole grips the post
    ("SCREW_L=5.5", "screw"),               # the original screw would poke through the main board
    ("WINDOW_X=9.8", "battery"),            # the cell no longer fits
    ("FAR_RELIEF_DEPTH=2.5", "roof"),       # a relief nearly through the part
    ("BOARD_W=25.5", "outline"),            # a wall outside the board's edge
    ("LIP_CLEAR=0", "lip"),                 # the raised end touches the boards' edges
    ("LIP_ABOVE=0.6", "lip"),               # the raised end stops short of the antenna board's face
    (['BLEND="square"', "LIP_MIN=0.01"], "lip"),             # square tips kept at full height to nothing
    (['BLEND="none"', "EDGE_R=0", "LIP_MIN=0.01"], "lip"),    # no round, and the square stop as thin as it comes
    ("HOLE_GAP=0.3", "lip"),                # the hole breaks into the seam: no ring of material round it
    ("CHAMFER_INSET=0", "mesh"),            # two cuts that meet in one circle: edges shared by four faces
    ("OPEN_THIN_WALLS=false", "wall"),      # the cuts as first drawn: 0.15 mm between a post's hole and its switch's relief
]


def selftest():
    failures = 0
    plants = PLANTED
    for define, expect in plants:
        defines = define if isinstance(define, list) else [define]
        rs = {n: ok for n, ok, _ in run(defines, quiet=True)}
        caught = not rs[expect]
        failures += not caught
        print(f"  {'caught' if caught else 'MISSED'}  -D {' -D '.join(defines):24s} expected '{expect}' to fail")
    print(f"self-test: {len(plants) - failures}/{len(plants)} planted faults caught")
    return failures == 0


def main(argv):
    if "--selftest" in argv:
        return 0 if selftest() else 1
    defines = [argv[i + 1] for i, a in enumerate(argv) if a == "-D"]
    rs = run(defines)
    bad = [n for n, ok, _ in rs if not ok]
    print(f"check: {len(rs) - len(bad)}/{len(rs)} pass" + (f"; failing: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
