"""Sketch sheet of lanyard-end variants, each drawn from spacer.scad as it builds, seen assembled from the antenna side.

Run:  uv run --python 3.12 --with shapely==2.1.2 python tools/lanyard_sheet.py OUT.png
"""
import pathlib, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import check  # noqa: E402
from shapely.geometry import Point, box, Polygon
from shapely.ops import unary_union

BOARD_W, BOARD_L, R = 24.30, 40.45, 5.80
# Round 2: a centred 2.5 mm hole, a tab built for strength, ends that flow into the board's outline.
# The hole sits 2.45 mm past the board's edge (1.2 mm clear of it), so each end's length is that plus its ligament.
HOLE = ['HOLE_D=2.5']
VARIANTS = [
    ("A", "shield: corner arcs to a 5.8 end arc", ['STYLE="hull"', 'HOLE="round"', "END_R=5.8", "TAB_LEN=8.25"] + HOLE),
    ("B", "taper: corner arcs to a 4.0 end arc", ['STYLE="hull"', 'HOLE="round"', "END_R=4.0", "TAB_LEN=6.45"] + HOLE),
    ("C", "round tongue, 5.8 end, 5.8 concave blends", ['STYLE="tongue"', 'HOLE="round"', "TONGUE_W=11.6", "TAB_LEN=8.25", "FILLET_R=5.8"] + HOLE),
    ("D", "small tongue, 4.0 end, 4.0 concave blends", ['STYLE="tongue"', 'HOLE="round"', "TONGUE_W=8.0", "TAB_LEN=6.45", "FILLET_R=4.0"] + HOLE),
    ("E", "plinth: the board's outline carried on", ['STYLE="plinth"', 'HOLE="slot"', "TAB_LEN=7.0", "SLOT=[2.5,2.5]", "SLOT_Y=2.45"] + HOLE),
    ("F", "stadium: a full-width round end", ['STYLE="hull"', 'HOLE="slot"', "END_R=12.15", "TAB_LEN=7.0", "SLOT=[2.5,2.5]", "SLOT_Y=2.45"] + HOLE),
]
TAU = 25.0   # MPa, in-plane shear strength of printed PETG along its perimeters: an ESTIMATE for comparing variants
S = 11                 # px per mm
TW, TH = 34 * S, 66 * S
X0, Y1 = -17, 3


def rounded(x0, y0, x1, y1, r):
    return box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, resolution=32)


def d(geom):
    out = ""
    for g in getattr(geom, "geoms", [geom]):
        for ring in [g.exterior, *g.interiors]:
            out += "M" + " L".join(f"{(x - X0) * S:.1f},{(Y1 - y) * S:.1f}" for x, y in ring.coords) + "Z "
    return out


def tile(letter, name, defines, ox, oy):
    p, s = check.build(defines)
    top = s["top"]
    board = rounded(-BOARD_W / 2, -BOARD_L, BOARD_W / 2, 0, R)
    end = top.difference(board.buffer(0.01))
    holes = [Polygon(r) for g in getattr(top, "geoms", [top]) for r in g.interiors if Polygon(r).centroid.y < -BOARD_L]
    walls = [h.exterior.distance(Polygon(g.exterior).exterior) for h in holes for g in getattr(top, "geoms", [top])]
    gaps = [h.distance(board) for h in holes]
    added = BOARD_L - (-top.bounds[1])
    t_mm = p["GAP"]
    ligs, necks = [], []
    for h in holes:
        hx, hy = h.centroid.x, h.centroid.y
        # ligament: hole edge to the end of the part, straight out along the pull
        end_y = top.bounds[1]
        ligs.append(h.bounds[1] - end_y)
        # neck: the narrowest section across the tab between the board's edge and the hole's centre
        ys = [-BOARD_L - i * 0.05 for i in range(int((-BOARD_L - hy) / 0.05) + 1)]
        widths = []
        for yy in ys:
            line = box(-30, yy - 0.005, 30, yy + 0.005)
            widths.append(top.intersection(line).area / 0.01)
        necks.append(min(widths) if widths else 0)
    sizes = []
    for h in holes:
        x0, y0, x1, y1 = h.bounds
        sizes.append(f"{x1 - x0:.1f}×{y1 - y0:.1f}")
    g = [f'<g transform="translate({ox},{oy})">',
         f'<rect width="{TW}" height="{TH}" fill="#f4f1ea"/>',
         f'<path d="{d(top)}" fill="#2b2b2b" fill-rule="evenodd"/>',
         f'<path d="{d(board)}" fill="#111" stroke="#c9a227" stroke-width="{0.5 * S}"/>',
         f'<path d="{d(Point(0, -21.5).buffer(7.2))}" fill="none" stroke="#c9a227" stroke-width="{0.35 * S}"/>']
    for x, y in [(-7.5, -4.5), (7.5, -4.5), (-7.5, -35.95), (7.5, -35.95)]:
        g.append(f'<path d="{d(Point(x, y).buffer(1.2))}" fill="#d8b64a"/>')
    for x in (-7.8, 7.8):
        g.append(f'<path d="{d(Point(x, -10.2).buffer(1.6))}" fill="#c9a227"/>')
    g.append(f'<text x="14" y="34" font-family="Helvetica" font-weight="bold" font-size="30">{letter}</text>')
    g.append(f'<text x="48" y="31" font-family="Helvetica" font-size="15">{name}</text>')
    info = [f"adds {-added:.1f} mm to the length" if added < 0 else "adds nothing"]
    if holes:
        info.append(f"hole {', '.join(sizes)} mm")
        info.append(f"wall ≥ {min(walls):.1f} mm, {min(gaps):.1f} mm off the board")
        info.append(f"ligament {min(ligs):.2f} mm, neck {min(necks):.1f} mm")
        info.append(f"tear-out ≈ {2 * min(ligs) * t_mm * TAU:.0f} N (estimate)")
    for i, t in enumerate(info):
        g.append(f'<text x="14" y="{TH - 14 - 19 * (len(info) - 1 - i)}" font-family="Helvetica" font-size="15">{t}</text>')
    g.append("</g>")
    return "".join(g)


def main(out):
    cols = 3
    rows = (len(VARIANTS) + cols - 1) // cols
    parts = [tile(l, n, dfs, (i % cols) * (TW + 10), (i // cols) * (TH + 10)) for i, (l, n, dfs) in enumerate(VARIANTS)]
    W, H = cols * (TW + 10) - 10, rows * (TH + 10) - 10
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}"><rect width="{W}" height="{H}" fill="white"/>{"".join(parts)}</svg>'
    with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as f:
        f.write(svg)
    subprocess.run(["rsvg-convert", f.name, "-o", out], check=True)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
