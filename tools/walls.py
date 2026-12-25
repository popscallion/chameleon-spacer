# Shared check, version 0.1.1. Change the original, not this copy: 73825cc9c6fc209f
"""Walls too thin to print, found on the exported mesh itself, whichever way they lie.

Guards against: a wall under the width a printer lays down cleanly, which comes out as a hole or a loose skin, or gets the
part refused by a print shop.

At each point of the surface, a ball as wide as the least wall is set against the inside. If the far side of the material
comes inside the ball, the wall there is thinner than the ball. Only a surface that faces the point counts (within 30
degrees of opposite), so an edge that tapers to nothing by design, a chamfer or a rounded rim, is not a wall, while a pin
or a rib is. Points stand SPACING apart; a thin spot smaller than about the least wall squared is let pass as a corner's tip.

The faces must look outward: run mesh_check first. Numbers are millimeters. License: MIT-0.
"""
import sys
from itertools import chain
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

SPACING = 0.2     # mm between the points looked at
FACING = 30.0     # degrees off exactly opposite that still make two sides of a wall
SLACK = 0.01      # mm: a wall drawn at exactly the least is not under it


def sample(tris, spacing=SPACING):
    """Points over the whole surface, none further than about a spacing from the next: (points, outward normals, the area
    each stands for)."""
    side = np.stack([tris[:, (i + 1) % 3] - tris[:, i] for i in range(3)], 1)
    length = np.linalg.norm(side, axis=2)
    normal = np.cross(side[:, 0], side[:, 1])
    double = np.linalg.norm(normal, axis=1)
    keep = double > 1e-9
    tris, length, normal, double = tris[keep], length[keep], normal[keep], double[keep]
    # lay a grid on each triangle, along its longest side and across it
    first = length.argmax(1)
    at = np.arange(len(tris))
    a, b, c = (tris[at, (first + i) % 3] for i in range(3))
    along = np.ceil(length.max(1) / spacing).astype(int)
    across = np.ceil(double / length.max(1) / spacing).astype(int)
    count = along * across
    t = np.repeat(at, count)
    k = np.arange(len(t)) - np.repeat(np.cumsum(count) - count, count)
    u, v = (k // across[t] + 0.5) / along[t], (k % across[t] + 0.5) / across[t]
    over = u + v > 1                                          # the grid's other half folds back onto the triangle
    u, v = np.where(over, 1 - u, u), np.where(over, 1 - v, v)
    pts = a[t] + u[:, None] * (b - a)[t] + v[:, None] * (c - a)[t]
    return pts, (normal / double[:, None])[t], (double / 2 / count)[t]


def thin_points(tris, least, spacing=SPACING):
    """Every sampled point where the material is thinner than least: (points, thickness there, the area each stands for)."""
    pts, normal, area = sample(tris, spacing)
    tree, limit = cKDTree(pts), least - SLACK
    thick = np.full(len(pts), np.inf)
    # the ball itself, and a small one at the point for walls so thin that the ball barely shows through them
    for center, radius in ((pts - normal * limit / 2, limit / 2), (pts, min(spacing, limit))):
        count = tree.query_ball_point(center, radius, return_length=True, workers=-1)
        some = np.flatnonzero(count)
        for part in np.array_split(some, len(some) // 50000 + 1):
            i = np.repeat(part, count[part])
            j = np.fromiter(chain.from_iterable(tree.query_ball_point(center[part], radius, workers=-1)), int, len(i))
            depth = np.einsum("ij,ij->i", pts[i] - pts[j], normal[i])
            far = (np.einsum("ij,ij->i", normal[i], normal[j]) < -np.cos(np.radians(FACING))) & (depth > 1e-6) & (depth < limit)
            np.minimum.at(thick, i[far], depth[far])
    thin = np.isfinite(thick)
    return pts[thin], thick[thin], area[thin]


def spots(tris, least, spacing=SPACING):
    """The thin places, worst first: dicts with the least thickness, the area (both sides), where the thinnest point is, and
    the box around it all."""
    pts, thick, area = thin_points(tris, least, spacing)
    if not len(pts):
        return []
    pairs = cKDTree(pts).query_pairs(max(least, 2 * spacing), output_type="ndarray")
    n = len(pts)
    _, label = connected_components(coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n)), directed=False)
    out = []
    for k in range(label.max() + 1):
        mine = label == k
        if area[mine].sum() >= least ** 2:                   # less is a corner's tip
            p = pts[mine]
            out.append(dict(thick=float(thick[mine].min()), area=float(area[mine].sum()),
                            at=p[thick[mine].argmin()], low=p.min(0), high=p.max(0)))
    return sorted(out, key=lambda s: s["thick"])


def faults(tris, least, known=(), spacing=SPACING):
    """Thin walls, as strings. known lists places already looked at and accepted, each ((x, y, z), radius, why): a thin spot
    lying wholly inside one is let pass. One that is no longer there is a fault, so the list cannot outlive its reasons."""
    out, used = [], set()
    for s in spots(tris, least, spacing):
        far = [i for i, (at, radius, _) in enumerate(known)
               if np.linalg.norm(np.maximum(abs(s["low"] - at), abs(s["high"] - at))) <= radius]
        used.update(far)
        if not far:
            x, y, z = s["at"]
            out.append(f"a wall {s['thick']:.2f} thick, under {least:g}, at ({x:.1f}, {y:.1f}, {z:.1f}), {s['area']:.1f} mm^2 of it")
    return out + [f"no thin wall at {tuple(at)} any more: take it off the list ({why})"
                  for i, (at, _, why) in enumerate(known) if i not in used]


def main(args):
    from mesh_check import read_stl
    least, paths, failed = float(args[0]), args[1:], 0
    for path in paths:
        found = faults(read_stl(path), least)
        print(("  ✗ " if found else "  ✓ ") + f"walls of {Path(path).name}, least {least:g}" + (": " + "; ".join(found) if found else ""))
        failed += bool(found)
    return 1 if failed or not paths else 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: walls.py LEAST_MM FILE.stl ...")
    sys.exit(main(sys.argv[1:]))
