# Shared check, version 0.2.0. Change the original, not this copy: 9fa087e17c0c6f23
"""Read an STL the way a slicer does and report what would break the print.

Guards against: a mesh with holes, or with edges that more than two faces share (a slicer fills or drops them, and the
part prints wrong or not at all); faces turned inside out; a part in more pieces than it should be, which comes off the
printer in bits; a file with nothing in it.

The mesh is judged twice, because each reading hides faults the other shows:
  as written   corners within 10 nm, which is as fine as the file's own numbers, are one point. Two cuts that meet exactly
               leave an edge here that four faces share, and welding can hide it.
  as a slicer  corners within 10 um of each other are welded, and the triangles that collapse are dropped. Two walls a
               few um apart become one here, and a gap or a fold shows that the file as written does not have.
A triangle that collapses is no fault by itself: CAD kernels write one at the tip of every ball and cone, and thousands
where one curved surface crosses another, and the part prints as it should if every edge left still has its two faces.

Not looked for: a surface that passes through itself. Numbers are millimeters. License: MIT-0.
"""
import hashlib
import re
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

MERGE = 0.01     # mm: a slicer's weld
REACH = 0.2      # mm: half a nozzle's width, the furthest apart that points welded into one may lie
WRITTEN = 1e-5   # mm: the same point, but for the rounding of the file's numbers


def read_stl(path):
    """The triangles of a binary or ASCII STL, (n, 3, 3). A file that holds none is an error, never an empty part."""
    data = Path(path).read_bytes()
    n = struct.unpack("<I", data[80:84])[0] if len(data) >= 84 else 0
    exact, text = 84 + 50 * n == len(data), b"vertex" in data[:2000].lower()
    if n and (exact or (not text and 84 + 50 * n < len(data))):          # some programs add bytes of their own at the end
        rec = np.frombuffer(data[84:84 + 50 * n], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]), count=n)
        tris = rec["v"].reshape(-1, 3, 3).astype(np.float64)
    else:
        corners = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data, re.IGNORECASE)
        if len(corners) % 3:
            raise ValueError(f"{path}: cut off in the middle of a triangle")
        tris = np.array(corners, dtype="S32").astype(np.float64).reshape(-1, 3, 3)
    if not len(tris):
        raise ValueError(f"{path}: no triangles in it; not an STL, or cut off")
    if not np.isfinite(tris).all():
        raise ValueError(f"{path}: a corner that is not a number")
    return tris


def weld(tris, tol=MERGE):
    """Weld the triangle soup's corners lying within tol of each other: (points, faces), faces indexing points."""
    pts = tris.reshape(-1, 3)
    pairs = cKDTree(pts).query_pairs(tol, output_type="ndarray")
    n = len(pts)
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    _, label = connected_components(graph, directed=False)
    # Points in a row, each within tol of the next, would all become one: a hole drawn as a fine circle would vanish whole.
    # A group that reaches too far is taken apart again: each point goes to the first one left that is within tol.
    low, high = np.full((label.max() + 1, 3), np.inf), np.full((label.max() + 1, 3), -np.inf)
    np.minimum.at(low, label, pts)
    np.maximum.at(high, label, pts)
    long = np.flatnonzero(np.linalg.norm(high - low, axis=1) > REACH)
    if len(long):
        label, fresh = label.copy(), label.max() + 1
        order = np.argsort(label, kind="stable")
        start = np.searchsorted(label[order], long)
        stop = np.searchsorted(label[order], long, side="right")
        for members in [order[i:j] for i, j in zip(start, stop)]:
            spots, back = np.unique(pts[members], axis=0, return_inverse=True)
            near, mine = cKDTree(spots).query_ball_point(spots, tol), np.full(len(spots), -1)
            for i in range(len(spots)):
                if mine[i] < 0:
                    mine[[j for j in near[i] if mine[j] < 0]] = fresh
                    fresh += 1
            label[members] = mine[back.reshape(-1)]
        label = np.unique(label, return_inverse=True)[1].reshape(-1)
    first = np.full(label.max() + 1, -1)
    for i in range(n - 1, -1, -1):
        first[label[i]] = i
    return pts[first], label.reshape(-1, 3)


def whole(faces):
    """Which triangles still have three corners of their own."""
    return (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])


def clean(tris):
    """What a slicer reads: corners welded within 10 um, the triangles that collapse dropped. Returns the soup."""
    pts, faces = weld(tris)
    keep = whole(faces)
    return pts[faces[keep]], int((~keep).sum())


def write_stl(path, tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(tris), dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]))
    rec["n"], rec["v"] = n, tris.reshape(-1, 9)
    Path(path).write_bytes(b"\0" * 80 + struct.pack("<I", len(tris)) + rec.tobytes())


def edge_faults(faces, reading):
    """Edges that do not have exactly two faces, or whose two faces do not look the same way."""
    if not len(faces):
        return []
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    _, used = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    bad = Counter(int(v) for v in used if v != 2)
    if bad:
        return [f"edges not shared by exactly two faces, {reading}: "
                + ", ".join(f"{n} used {k} time(s)" for k, n in sorted(bad.items()))]
    # two faces that look the same way run along their shared edge in opposite directions
    if len(np.unique(edges, axis=0)) != len(edges):
        return [f"some faces are turned inside out, {reading}"]
    return []


def surfaces(pts, faces):
    """The volume each separate surface holds: less than nothing for one that looks inward, round a hollow. Faces belong
    together where they share an edge; two bodies that touch at a corner are still two."""
    edges = np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    _, edge = np.unique(edges, axis=0, return_inverse=True)
    n, face = len(faces), np.tile(np.arange(len(faces)), 3)
    size = n + int(edge.max()) + 1
    _, label = connected_components(coo_matrix((np.ones(3 * n), (face, n + edge.reshape(-1))), shape=(size, size)), directed=False)
    a, b, c = (pts[faces[:, i]] for i in range(3))
    return np.bincount(np.unique(label[:n], return_inverse=True)[1].reshape(-1), np.einsum("ij,ij->i", a, np.cross(b, c)) / 6)


def check_tris(tris, pieces=1, hollows=0):
    """Faults in a triangle soup (n, 3, 3): a list of strings, empty when the mesh is sound. pieces is how many separate
    bodies the file should hold, and hollows how many sealed hollows (None: any number)."""
    if not len(tris):
        return ["no triangles"]
    _, as_written = weld(tris, WRITTEN)
    pts, welded = weld(tris)
    left = welded[whole(welded)]
    if not len(left):
        return ["nothing is left once corners within 10 um are welded"]
    faults = edge_faults(as_written[whole(as_written)], "as written") + edge_faults(left, "as a slicer welds it")
    volumes = surfaces(pts, left)
    outward, inward = int((volumes > 0).sum()), int((volumes <= 0).sum())
    if not outward:
        return faults + ["the mesh holds no volume, or is wholly inside out"]
    if pieces is not None and outward != pieces:
        faults.append(f"{outward} separate pieces, not {pieces}")
    if hollows is not None and inward != hollows:
        faults.append(f"{inward} surface(s) looking inward, round a sealed hollow or inside out, not {hollows}")
    return faults


def edited(folder=Path(__file__).parent, names=("mesh_check.py", "walls.py")):
    """The shared checks in a folder that are not as released: each copy's first line carries its fingerprint. Copies
    changed in place drift apart, and nobody notices which one is right."""
    out = []
    for path in (Path(folder) / n for n in names):
        first, _, rest = path.read_bytes().partition(b"\n") if path.exists() else (b"", b"", b"")
        if not first.startswith(b"# Shared check, ") or first.split()[-1].decode() != hashlib.sha256(rest).hexdigest()[:16]:
            out.append(f"{path.name} is missing or was changed here: change the original and copy it again")
    return out


def main(paths):
    failed = 0
    for path in paths:
        try:
            faults = check_tris(read_stl(path))
        except (OSError, ValueError) as e:
            faults = [str(e)]
        print(("  ✗ " if faults else "  ✓ ") + f"mesh {Path(path).name}" + (": " + "; ".join(faults) if faults else ""))
        failed += bool(faults)
    return 1 if failed or not paths else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
