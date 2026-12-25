"""Check the built spacer against the boards. Exits non-zero on any failure.

It reads the part as OpenSCAD builds it (its mesh, and slices of it; not a second drawing of it) and compares it with the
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
  wall         no wall or roof is thinner than 0.8 mm (two 0.4 mm lines), wherever it is and whichever way it lies
               (tools/walls.py, on the built part)
  mesh         the built part is one closed piece, as written and as a slicer reads it with corners within 10 um welded
               (tools/mesh_check.py)
  gap          the faces the boards rest on are as far apart as the numbers above take them to be
  file         out/spacer.stl is the part spacer.scad builds now, not an older one
  outline      the part stays within the board's outline (grown 0.05 mm) but for the lanyard tab
  lip          where the end is thickened, its faces sit flush with both boards' outer faces, it stays 0.15 mm or
               more off the boards' edges at both levels, nothing stands over 0.3 mm proud where the end is narrower
               than 0.8 mm in plan, and material rings the
               lanyard hole at both levels (no slot from the hole to the seam)

Run:   uv run --python 3.12 --with shapely==2.1.2 --with scipy==1.18.1 python tools/check.py [-D NAME=VALUE ...]
Self-test (plants faults and expects each to fail):  ... python tools/check.py --selftest
"""

import json
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import mesh_check  # noqa: E402
import walls  # noqa: E402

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
OUTLINE_GROW = 0.05
SCREW_D = 1.6          # mm: the likely thread, M1.6 (an M1.4 does not hold in the posts)
LIP_EDGE_CLEAR = 0.15  # mm: the raised end must not touch a board's edge (its design value is LIP_CLEAR, 0.2)
MIN_PRINT_WALL = 0.8   # mm: two 0.4 mm lines; judged here, not taken from the part's own LIP_MIN
SAME = 0.02            # mm: a face of the built part this close to its number is where it should be
RAISED_LOW = 0.3       # mm: a raised part lower than this (1.5 layers) over thin ground is a bump, not a wall


RUNNING = threading.Semaphore(8)   # OpenSCADs at once


def openscad(defines, out, slice_, scad):
    args = ["openscad", "-o", str(out), "-D", f"SLICE={slice_}"] + (["--export-format", "binstl"] if out.suffix == ".stl" else [])
    for d in defines:
        args += ["-D", d]
    with RUNNING:
        r = subprocess.run(args + [str(scad)], capture_output=True, text=True)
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


SLICES = {"bottom": 1, "mid": 2, "top": 3, "lip_above": 4, "lip_below": 5, "low_above": 6, "low_below": 7}


def build(defines, scad=SCAD):
    """The numbers spacer.scad echoes, its slices, and the built part's STL as bytes and as triangles."""
    with tempfile.TemporaryDirectory() as td, ThreadPoolExecutor(8) as pool:
        td = pathlib.Path(td)
        solid = pool.submit(openscad, defines, td / "solid.stl", 0, scad)
        for _ in pool.map(lambda n: openscad(defines, td / f"{n}.svg", SLICES[n], scad), SLICES):
            pass
        log = solid.result()
        slices = {n: svg_polygons(td / f"{n}.svg") for n in SLICES}
        stl, tris = (td / "solid.stl").read_bytes(), mesh_check.read_stl(td / "solid.stl")
    m = re.search(r'ECHO: "CHECK ([^"]+)"', log)
    if not m:
        raise SystemExit("spacer.scad did not echo its CHECK line")
    return {k: float(v) for k, v in (kv.split("=") for kv in m.group(1).split())}, slices, stl, tris


def seats(tris):
    """How high the two faces are that the boards rest on, read from the part: the flat ground between the boards."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    flat = np.abs(n[:, 2]) > 0.9999 * np.linalg.norm(n, axis=1)
    z, between = tris[:, 0, 2], tris[:, :, 1].min(1) > -35.0       # nearer the socket than the raised end
    return z[flat & between & (n[:, 2] < 0)].min(), z[flat & between & (n[:, 2] > 0)].max()


def rows(defines, scad=SCAD, thin_walls=True):
    """Every row: (name, passes, detail). Looking for thin walls takes the longest, so it can be left out."""
    p, s, stl, tris = build(defines, scad)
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

    if thin_walls:
        thin = walls.faults(tris, MIN_PRINT_WALL)
        row("wall", not thin, "; ".join(thin) or f"no wall or roof under {MIN_PRINT_WALL} mm")
    broken = mesh_check.check_tris(tris)
    row("mesh", not broken, "; ".join(broken) or "one closed piece")

    low, high = seats(tris)
    row("gap", abs(low) < SAME and abs(high - p["GAP"]) < SAME,
        f"the boards rest at {low:.2f} and {high:.2f} on the built part (the numbers say 0 and {p['GAP']})")
    if not defines and scad == SCAD:
        path = ROOT / "out" / "spacer.stl"
        row("file", path.exists() and path.read_bytes() == stl, f"out/{path.name} is " + (
            "what spacer.scad builds" if path.exists() and path.read_bytes() == stl else "not what spacer.scad builds now: run make"))

    o = KEEP["outline_main"]
    allowed = box(o["x0"], o["y0"], o["x1"], o["y1"]).buffer(OUTLINE_GROW, join_style=2)
    allowed = unary_union([allowed, box(o["x0"] - 1, o["y0"] - p["TAB_LEN"] - 1, o["x1"] + 1, o["y0"] + 5.8)])
    out_area = s["top"].difference(allowed).area
    row("outline", out_area < 1e-4, f"{out_area:.3f} mm2 outside the board outline and the tab's band")
    if p.get("LIP", 0):
        board = box(-p["BOARD_W"] / 2 + p["BOARD_R"], -p["BOARD_L"] + p["BOARD_R"],
                    p["BOARD_W"] / 2 - p["BOARD_R"], -p["BOARD_R"]).buffer(p["BOARD_R"], resolution=64)
        below, above = -tris[:, :, 2].min(), tris[:, :, 2].max() - p["GAP"]      # as built, not as numbered
        flush = abs(above - p["BOARD_T"]) < SAME and abs(below - p["BOARD_T"]) < SAME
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
            f"raised {above:.2f} above and {below:.2f} below for {p['BOARD_T']} mm boards"
            f" ({'flush' if flush else 'NOT flush'}); {edge:.2f} mm off the boards' edges (need {LIP_EDGE_CLEAR});"
            f" raised over thin ground {sliver:.3f} mm2; {area:.1f} mm2 in section; hole ringed by material: {'yes' if ringed else 'NO'}")
    return out


PLANTED = [   # a fault, planted by a changed number, and the row that must fail
    (["GAP=3.0"], "usb"),                       # the socket would touch the antenna board
    (["SWITCH_POCKET_DEPTH=0"], "contact"),     # the face lands on the switches' pads
    (["POST_HOLE_D=2.6"], "posts"),             # the hole grips the post
    (["POST_H=2.7"], "posts_short"),            # the posts would near the antenna board and set the gap themselves
    (["USB_NOTCH_DEPTH=7.4"], "usb"),           # the notch touches the back of the socket
    (["SCREW_L=5.5"], "screw"),                 # the original screw would poke through the main board
    (["WINDOW_X=9.8"], "battery"),              # the cell no longer fits
    (["WINDOW_X=12.2"], "mesh"),                # the window cuts through both sides: a part in two pieces
    (["FAR_RELIEF_DEPTH=2.5"], "wall"),         # a relief nearly through the part
    (["BOARD_W=25.5"], "outline"),              # a wall outside the board's edge
    (["LIP_CLEAR=0"], "lip"),                   # the raised end touches the boards' edges
    (["LIP_ABOVE=0.6"], "lip"),                 # the raised end stops short of the antenna board's face
    (['BLEND="square"', "LIP_MIN=0.01"], "lip"),             # square tips kept at full height to nothing
    (['BLEND="none"', "EDGE_R=0", "LIP_MIN=0.01"], "lip"),    # no round, and the square stop as thin as it comes
    (["HOLE_GAP=0.3"], "lip"),                  # the hole breaks into the seam: no ring of material round it
    (["CHAMFER_INSET=0"], "mesh"),              # two cuts that meet in one circle: edges shared by four faces
    (["OPEN_THIN_WALLS=false"], "wall"),        # the cuts as first drawn: 0.15 mm between a post's hole and its switch's relief
]
BUILT_WRONG = [   # the numbers left alone and the shape changed under them: what only the built part shows
    ("the raised end 0.3 short of both boards' faces", "lip",
     [("GAP + LIP_ABOVE * sv", "GAP + (LIP_ABOVE - 0.3) * sv"), ("-LIP_BELOW * sv", "-(LIP_BELOW - 0.3) * sv")]),
    ("a switch's relief cut 0.9 too deep", "wall",
     [("if (SWITCH_POCKET_DEPTH > z) for", "if (SWITCH_POCKET_DEPTH + 0.9 > z) for"),
      ("for (d = [SWITCH_POCKET_DEPTH,", "for (d = [SWITCH_POCKET_DEPTH, SWITCH_POCKET_DEPTH + 0.9,")]),
    ("the band between the boards 0.1 thinner", "gap", [("module band() {", "module band() { scale([1, 1, 3.0 / 3.1])")]),
]


def selftest():
    source = SCAD.read_text()
    with tempfile.TemporaryDirectory() as td:
        jobs = [(" ".join(f"-D {d}" for d in defines), expect, defines, SCAD) for defines, expect in PLANTED]
        for i, (label, expect, changes) in enumerate(BUILT_WRONG):
            text = source
            for old, new in changes:
                if old not in text:
                    raise SystemExit(f"the self-test no longer finds its place in spacer.scad: {old}")
                text = text.replace(old, new)
            path = pathlib.Path(td) / f"wrong{i}.scad"
            path.write_text(text)
            jobs.append((label, expect, [], path))
        with ThreadPoolExecutor(6) as pool:
            failed = list(pool.map(lambda job: {n for n, ok, _ in rows(job[2], job[3], thin_walls=job[1] == "wall") if not ok}, jobs))
            asis = pool.submit(rows, []).result()
    missed = 0
    for (label, expect, _, _), found in zip(jobs, failed):
        missed += expect not in found
        print(f"  {'caught' if expect in found else 'MISSED'}  {label}: '{expect}' must fail")
    for label, bad in (("the part as it is passes every row", [n for n, ok, _ in asis if not ok]),
                       ("the shared checks are as released", mesh_check.edited())):
        missed += bool(bad)
        print(f"  {'WRONG ' if bad else 'right '}  {label}" + (f": {', '.join(bad)}" if bad else ""))
    print(f"self-test: {len(jobs)} planted faults, 2 right cases, {missed} wrong")
    return missed == 0


def main(argv):
    if "--selftest" in argv:
        return 0 if selftest() else 1
    defines = [argv[i + 1] for i, a in enumerate(argv) if a == "-D"]
    rs = rows(defines)
    for name, ok, detail in rs:
        print(f"  {'PASS' if ok else 'FAIL'}  {name:12s} {detail}")
    bad = [n for n, ok, _ in rs if not ok]
    print(f"check: {len(rs) - len(bad)}/{len(rs)} pass" + (f"; failing: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
