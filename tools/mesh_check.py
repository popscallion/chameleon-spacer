# Shared check, version 0.1.1. Change the original, not this copy: e53133d5fe8fbdf0
"""Read an STL the way a slicer does and report what would break the print.

Guards against: a mesh with holes, or with edges that more than two faces share (a slicer fills or drops them, and the
part prints wrong or not at all); faces turned inside out; a part in more pieces than it should be, which comes off the
printer in bits; a file with nothing in it.

The mesh is judged twice, because each reading hides faults the other shows:
  as written   corners within 10 nm, which is as fine as the file's own numbers, are one point. Two cuts that meet exactly
               leave an edge here that four faces share, or a face with two corners at one point; welding hides both.
  as a slicer  corners within 10 um of each other are welded, and the triangles that collapse are dropped. Two walls a
               few um apart become one here, and a gap or a fold shows that the file as written does not have.
A triangle that collapses only in the slicer's reading is no fault by itself: CAD kernels leave thousands where a curved
surface crosses another, and the part prints as it should if every edge left still has its two faces.

Numbers are millimeters. License: MIT-0.
"""
import hashlib
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

MERGE = 0.01     # mm: a slicer's weld
WRITTEN = 1e-5   # mm: the same point, but for the rounding of the file's numbers


def read_stl(path):
    """The triangles of a binary or ASCII STL, (n, 3, 3). A file that holds none is an error, never an empty part."""
    data = Path(path).read_bytes()
    tris = None
    if len(data) >= 84:
        n = struct.unpack("<I", data[80:84])[0]
        if 84 + 50 * n == len(data):
            rec = np.frombuffer(data[84:], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]), count=n)
            tris = rec["v"].reshape(-1, 3, 3).astype(np.float64)
    if tris is None:
        corners = [line.split()[1:4] for line in data.decode("ascii", "replace").splitlines()
                   if line.split()[:1] == ["vertex"]]
        if len(corners) % 3:
            raise ValueError(f"{path}: cut off in the middle of a triangle")
        tris = np.array(corners, dtype=np.float64).reshape(-1, 3, 3)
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


def count_pieces(faces):
    """How many separate surfaces the faces make: two for a part in two bits, or for one with a sealed hollow in it."""
    n = int(faces.max()) + 1
    a, b = np.concatenate([faces[:, 0], faces[:, 1]]), np.concatenate([faces[:, 1], faces[:, 2]])
    _, label = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False)
    return len(np.unique(label[faces[:, 0]]))


def check_tris(tris, pieces=1):
    """Faults in a triangle soup (n, 3, 3): a list of strings, empty when the mesh is sound. pieces is how many separate
    surfaces the file should hold (None: any number)."""
    if not len(tris):
        return ["no triangles"]
    _, as_written = weld(tris, WRITTEN)
    _, welded = weld(tris)
    faults = edge_faults(as_written[whole(as_written)], "as written")
    gone = int((~whole(as_written)).sum())
    if gone:
        faults.append(f"{gone} face(s) with two corners at one point, as written: two cuts that meet exactly?")
    left = welded[whole(welded)]
    if not len(left):
        return faults + ["nothing is left once corners within 10 um are welded"]
    faults += edge_faults(left, "as a slicer welds it")
    n = count_pieces(left)
    if pieces is not None and n != pieces:
        faults.append(f"{n} separate pieces, not {pieces}")
    if np.einsum("ij,ij->", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])) <= 0:
        faults.append("the mesh holds no volume, or is wholly inside out")
    return faults


def edited(folder=Path(__file__).parent):
    """The shared checks in a folder that are no longer what was released: each copy's first line carries its fingerprint.
    Copies changed in place drift apart, and nobody notices which one is right."""
    out = []
    for path in sorted(Path(folder).glob("*.py")):
        first, _, rest = path.read_text().partition("\n")
        if first.startswith("# Shared check, version ") and first.split()[-1] != hashlib.sha256(rest.encode()).hexdigest()[:16]:
            out.append(f"{path.name} was changed here: change the original and copy it again")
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
