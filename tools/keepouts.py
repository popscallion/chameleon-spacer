"""Read the Chameleon Ultra's published Gerbers and write what the spacer must respect.

The spacer sits between the main board's inner face (its bottom layer, the face carrying the
USB-C socket, the two buttons and the battery) and the antenna board. This script reads the
upstream manufacturing files in board/ and writes board/keepouts.json:

- the board outline's extent, from the mechanical layer (GM1);
- every paste-layer pad on the main board's inner face (GBP), grouped into clusters, so that
  no part of the spacer's lower face lands on a component;
- the plated holes the posts sit in, and the USB-C shell slots.

Coordinates are the boards' own, in millimetres: x across the board (0 at its centre line),
y along it (0 at the USB-C edge, negative towards the far end), seen from the antenna side.

Run:  uv run --python 3.12 --with gerbonara==1.6.3 python tools/keepouts.py
"""

import io
import json
import pathlib
import re
import zipfile

from gerbonara import ExcellonFile, GerberFile
from gerbonara.utils import MM

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAIN = ROOT / "board" / "Chameleon_nrf52_ultra_main_V1.0.zip"
ANT = ROOT / "board" / "Chameleon_nrf52_ultra_ant_V1.0.zip"
GAP = 0.8  # mm: pads closer than this are one component's (a footprint's pads sit < 0.8 mm apart)


def member(zf, suffix):
    name = next(n for n in zf.namelist() if n.upper().endswith(suffix))
    return name, zf.read(name)


def gerber(zf, suffix):
    name, data = member(zf, suffix)
    return GerberFile.from_string(data.decode("latin-1"), filename=name)


def boxes(g):
    out = []
    for o in g.objects:
        try:
            (x0, y0), (x1, y1) = o.bounding_box(MM)
        except Exception:  # an object with no extent (an aperture definition, a comment)
            continue
        out.append([x0, y0, x1, y1])
    return out


def touches(a, b, gap):
    return b[0] < a[2] + gap and b[2] > a[0] - gap and b[1] < a[3] + gap and b[3] > a[1] - gap


def cluster(bs, gap=GAP):
    cl = [b[:] + [1] for b in bs]
    merged = True
    while merged:
        merged = False
        for i in range(len(cl)):
            for j in range(i + 1, len(cl)):
                if touches(cl[i], cl[j], gap):
                    a, b = cl[i], cl.pop(j)
                    cl[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]), a[4] + b[4]]
                    merged = True
                    break
            if merged:
                break
    return [{"x0": round(c[0], 3), "y0": round(c[1], 3), "x1": round(c[2], 3), "y1": round(c[3], 3), "pads": c[4]}
            for c in sorted(cl, key=lambda c: -c[3])]


def holes(zf, suffix):
    name, data = member(zf, suffix)
    ex = ExcellonFile.from_string(data.decode("latin-1"), filename=name)
    out = []
    for o in ex.drills():
        (x0, y0), (x1, y1) = o.bounding_box(MM)
        d = round(o.tool.diameter, 3) if hasattr(o, "tool") else None
        out.append({"x": round((x0 + x1) / 2, 3), "y": round((y0 + y1) / 2, 3), "d": d,
                    "w": round(x1 - x0, 3), "h": round(y1 - y0, 3), "plated": bool(getattr(o, "plated", True))})
    return out


def slots(text):
    """Routed slots (G00 to the start, G01 to the end). Parsed by hand: the library reads none from this file.
    Format 4:4 with leading zeros kept (METRIC,LZ), so trailing zeros are dropped: pad to 8 digits, then 4.4."""
    tool = float(re.search(r"T\d+F00S00C([\d.]+)", text).group(1))
    num = lambda v: (-1 if v.startswith("-") else 1) * int(v.lstrip("-").ljust(8, "0")) / 1e4
    out, x, y = [], None, None
    for line in text.splitlines():
        m = re.match(r"G0([01])(?:X(-?\d+))?(?:Y(-?\d+))?", line)
        if not m:
            continue
        nx = num(m.group(2)) if m.group(2) else x
        ny = num(m.group(3)) if m.group(3) else y
        if m.group(1) == "1":
            out.append({"x": round(x, 3), "y0": round(max(y, ny), 3), "y1": round(min(y, ny), 3), "w": tool})
        x, y = nx, ny
    return out


def main():
    with zipfile.ZipFile(MAIN) as zm, zipfile.ZipFile(ANT) as za:
        (ox0, oy0), (ox1, oy1) = gerber(zm, ".GM1").bounding_box(MM)
        (ax0, ay0), (ax1, ay1) = gerber(za, ".GM1").bounding_box(MM)
        round_holes = holes(zm, "-ROUNDHOLES.TXT")
        slot_holes = slots(member(zm, "-SLOTHOLES.TXT")[1].decode("latin-1"))
        inner = cluster(boxes(gerber(zm, ".GBP")))
        ant_paste = [n for n in za.namelist() if n.upper().endswith((".GTP", ".GBP"))]
    posts = [h for h in round_holes if h["w"] > 2.0]
    out = {
        "source": "RfidResearchGroup/ChameleonUltra hardware/ultra, V1.0 Gerbers (GPL-3.0)",
        "units": "mm; x across (0 = centre line), y along (0 = USB-C edge, negative to the far end), seen from the antenna side",
        "outline_main": {"x0": round(ox0, 3), "y0": round(oy0, 3), "x1": round(ox1, 3), "y1": round(oy1, 3)},
        "outline_antenna": {"x0": round(ax0, 3), "y0": round(ay0, 3), "x1": round(ax1, 3), "y1": round(ay1, 3)},
        "post_holes": posts,
        "usb_shell_slots": slot_holes,
        "inner_face_pad_clusters": inner,
        "antenna_board_has_paste_layers": bool(ant_paste),
    }
    (ROOT / "board" / "keepouts.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"outline {ox1 - ox0:.2f} x {oy1 - oy0:.2f} mm; {len(posts)} post holes; {len(inner)} pad clusters on the inner face; "
          f"antenna board paste layers: {ant_paste or 'none'}")


if __name__ == "__main__":
    main()
