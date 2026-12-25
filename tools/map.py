"""Draw the main-board face of the built spacer over the components it must clear: docs/clearance-map.png.

Run:  uv run --python 3.12 --with shapely==2.1.2 --with scipy==1.18.1 python tools/map.py   (needs rsvg-convert)
"""
import pathlib, re, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import check  # noqa: E402
from shapely.geometry import Point, Polygon, box

ROOT = pathlib.Path(__file__).resolve().parent.parent
K = check.KEEP


def section(n):
    """One of spacer.scad's 2D sections. OpenSCAD's SVG is one <path> of absolute M/L/z rings, y down; rings nest."""
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "section.svg"
        check.openscad([f"SLICE={n}"], out)
        text = out.read_text()
    shape = Polygon()
    for ring in re.split(r"[zZ]", " ".join(re.findall(r'd="([^"]+)"', text))):
        pts = [(float(x), -float(y)) for x, y in re.findall(r"(-?[\d.]+)[ ,](-?[\d.]+)", ring)]
        if len(pts) >= 3:
            shape = shape.symmetric_difference(Polygon(pts).buffer(0))
    return shape


p, _ = check.build()
s = {"bottom": section(1), "top": section(2)}
S = 20  # px per mm
X0, Y1 = -14, 2
W, H = 28 * S, 52 * S

def path(geom):
    gs = getattr(geom, "geoms", [geom])
    d = ""
    for g in gs:
        for ring in [g.exterior, *g.interiors]:
            d += "M" + " L".join(f"{(x - X0) * S:.1f},{(Y1 - y) * S:.1f}" for x, y in ring.coords) + "Z "
    return d

o = K["outline_main"]
parts = [f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<path d="{path(box(o["x0"], o["y0"], o["x1"], o["y1"]))}" fill="none" stroke="#999" stroke-dasharray="6 4"/>',
         f'<path d="{path(s["top"])}" fill="#d9e8f5" stroke="#6a8fb5"/>',
         f'<path d="{path(s["bottom"])}" fill="#2f6aa3" fill-rule="evenodd"/>']
for c in K["inner_face_pad_clusters"]:
    parts.append(f'<path d="{path(box(c["x0"], c["y0"], c["x1"], c["y1"]))}" fill="#e8a33a" stroke="#a0640a"/>')
for h in K["post_holes"]:
    parts.append(f'<path d="{path(Point(h["x"], h["y"]).buffer(p["POST_D"] / 2))}" fill="#c9a227" stroke="#7a5c00"/>')
usb = box(p["USB_X"] - p["USB_W"] / 2, -p["USB_D"], p["USB_X"] + p["USB_W"] / 2, 0.5)
parts.append(f'<path d="{path(usb)}" fill="none" stroke="#b00" stroke-width="2"/>')
y0 = p["WINDOW_Y0"] - 0.3
parts.append(f'<path d="{path(box(-p["BATTERY_X"] / 2, y0 - p["BATTERY_Y"], p["BATTERY_X"] / 2, y0))}" fill="none" stroke="#2a2" stroke-width="2" stroke-dasharray="8 4"/>')
legend = ["main-board face of the spacer (solid blue)", "relieved / antenna face only (pale blue)",
          "component pads on the main board (orange)", "posts (gold)", "USB-C body (red)", "20 x 20 cell (green dashes)"]
for i, t in enumerate(legend):
    parts.append(f'<text x="10" y="{H - 10 - 22 * (len(legend) - 1 - i)}" font-family="Helvetica" font-size="16">{t}</text>')
svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}">{"".join(parts)}</svg>'
with tempfile.NamedTemporaryFile("w", suffix=".svg") as f:
    f.write(svg)
    f.flush()
    subprocess.run(["rsvg-convert", f.name, "-o", str(ROOT / "docs" / "clearance-map.png")], check=True)
print("docs/clearance-map.png")
