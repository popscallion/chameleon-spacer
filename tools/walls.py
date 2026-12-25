# Shared check, version 0.4.0. Change the original, not this copy: 699a3b0c9d0215e3
"""Walls, webs and pins too thin to print, found on the exported mesh itself, whichever way they lie.

Guards against: material under the width a printer lays down cleanly, which comes out as a hole or a loose skin, or gets the
part refused by a print shop.

Two questions are asked at points all over the surface, a fifth of the least wall apart:
  facing   Set a ball as wide as the least wall against the inside, at the point. Does it run into a surface that faces the
           point, within 30 degrees? Then there is a wall between them thinner than the ball. An inside edge or tip, such as
           the bottom of a groove or of a drilled hole, faces every way between the surfaces that meet in it, and two of
           them may face each other.
  room     Is there a place near by where the ball fits at all? A pin or strut with three or five sides has no two that face
           each other, but no ball fits in it. Near by is 1.25 times the least wall, further than any corner is from a ball
           pushed into it, and further than the edge of a wedge of 35 degrees.
So a chamfer, a rounded rim or a blunt wedge, which taper to nothing by design, are not walls.

Numbers are millimeters. License: MIT-0.
"""
import sys
from itertools import chain
from pathlib import Path

import numpy as np
from scipy.optimize import nnls
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mesh_check import weld, whole  # noqa: E402

FINE = 5          # points to a least wall
FACING = 30.0     # degrees off exactly opposite that still make two sides of a wall
FAR = 1.25        # least walls from a point to the nearest ball that fits
ROOM = 0.97       # of the ball must fit: the flats that a round pin is drawn with leave a little less than its width
SPOT = 0.5        # least walls squared: less area than this, both sides together, is a corner's tip
LINES = 60        # places in a thin spot where the thickness is measured, to say how thin it is
SLACK = 0.01      # mm: a wall drawn at exactly the least is not under it, nor a round pin for the flats it is drawn with


def cut_up(count):
    """For each of several runs of count[i] things: which run each belongs to, and its place in it."""
    run = np.repeat(np.arange(len(count)), count)
    return run, np.arange(len(run)) - np.repeat(np.cumsum(count) - count, count)


def sample(tris, spacing):
    """Points over the whole surface, no place on it further than a spacing from one: (points, outward normals, the area each
    stands for)."""
    side = np.stack([tris[:, (i + 1) % 3] - tris[:, i] for i in range(3)], 1)
    length = np.linalg.norm(side, axis=2)
    normal = np.cross(side[:, 0], side[:, 1])
    double = np.linalg.norm(normal, axis=1)
    keep = double > 1e-9
    tris, length, normal, double = tris[keep], length[keep], normal[keep], double[keep]
    first, at = length.argmax(1), np.arange(len(tris))
    a, b, c = (tris[at, (first + i) % 3] for i in range(3))
    base, normal = length.max(1), normal / double[:, None]
    # strips across the longest side, and in each as many points as its own height asks for: a narrow corner gets its share
    t, i = cut_up(np.ceil(base / spacing).astype(int))
    strips = np.ceil(base / spacing)[t]
    u = (i + 0.5) / strips
    foot = np.clip(np.einsum("ij,ij->i", c - a, b - a) / base ** 2, 1e-9, 1 - 1e-9)[t]
    share = np.where(u < foot, u / foot, (1 - u) / (1 - foot))               # of the full height, at this strip
    height = double[t] / base[t] * share
    s, j = cut_up(np.ceil(height / spacing).astype(int))
    count = np.ceil(height / spacing)[s]
    v = (j + 0.5) / count * share[s]
    t, u, foot = t[s], u[s], foot[s]
    pts = a[t] + (u - v * foot)[:, None] * (b - a)[t] + v[:, None] * (c - a)[t]
    area = share[s] / strips[s] / count
    area *= (double / 2 / np.bincount(t, area))[t]
    normal = normal[t]
    # fine facets bring far more points than the spacing asks for: one stands for all its near neighbors that look its way
    key = np.hstack([np.floor(pts / (spacing / 2)), np.round(normal * 4)]).astype(np.int64)
    _, keep, group = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return pts[keep], normal[keep], np.bincount(group.reshape(-1), area)


class Folds:
    """Points along the edges and at the tips where the surface folds inward, by 20 degrees or more, and which ways each faces:
    every way between the surfaces that meet there."""
    def __init__(self, tris, spacing):
        pts, faces = weld(tris, 1e-5)
        faces = faces[whole(faces)]
        a, b, c = (pts[faces[:, i]] for i in range(3))
        normal = np.cross(b - a, c - a)
        size = np.linalg.norm(normal, axis=1)
        faces, normal = faces[size > 1e-9], normal[size > 1e-9] / size[size > 1e-9, None]
        ends = np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
        third, face = np.concatenate([faces[:, 2], faces[:, 0], faces[:, 1]]), np.tile(np.arange(len(faces)), 3)
        order = np.lexsort((ends[:, 1], ends[:, 0]))
        ends, third, face = ends[order], third[order], face[order]
        pair = np.flatnonzero((ends[:-1] == ends[1:]).all(1))                # the two faces of each edge
        p, q, f, g, tip = ends[pair, 0], ends[pair, 1], face[pair], face[pair + 1], third[pair + 1]
        turn = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", normal[f], normal[g]), -1, 1)))
        inward = np.einsum("ij,ij->i", pts[tip] - pts[p], normal[f]) > 0
        sharp = np.flatnonzero(inward & (turn > 20))
        middle = normal[f[sharp]] + normal[g[sharp]]
        middle /= np.maximum(np.linalg.norm(middle, axis=1), 1e-12)[:, None]
        span = pts[q[sharp]] - pts[p[sharp]]
        length = np.linalg.norm(span, axis=1)
        steps = np.ceil(length / spacing)
        e, i = cut_up(steps.astype(int))
        # a tip: a corner none of whose edges folds outward, and whose faces together spread wide
        blunt = np.ones(len(pts), bool)
        blunt[np.concatenate([p[~inward & (turn > 1)], q[~inward & (turn > 1)]])] = False
        corner, own = np.concatenate([faces[:, k] for k in range(3)]), np.tile(np.arange(len(faces)), 3)
        order = np.argsort(corner, kind="stable")
        tips, first = np.unique(corner[order], return_index=True)
        self.around = {}                                                     # a tip's number: the normals of the faces round it
        for v, mine in zip(tips, np.split(own[order], first[1:])):
            if blunt[v]:
                round_it = np.unique(np.round(normal[mine], 6), axis=0)
                if (round_it @ round_it.T).min() < np.cos(np.radians(20)):
                    self.around[len(e) + len(self.around)] = (v, round_it)
        at = [v for v, _ in self.around.values()]
        self.pts = np.vstack([pts[p[sharp]][e] + ((i + 0.5) / steps[e])[:, None] * span[e], pts[at]])
        self.edges, self.run = len(e), np.concatenate([(length / steps)[e], np.zeros(len(at))])
        self.way, self.middle, self.spread = (span / length[:, None])[e], middle[e], turn[sharp][e] / 2

    def off(self, j, way):
        """How many degrees each fold j is from facing the way given with it."""
        out, edge = np.zeros(len(j)), j < self.edges
        k, u = j[edge], way[edge]
        along = np.einsum("ij,ij->i", u, self.way[k])
        level = u - along[:, None] * self.way[k]
        level /= np.maximum(np.linalg.norm(level, axis=1), 1e-12)[:, None]
        round_it = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", level, self.middle[k]), -1, 1)))
        out[edge] = np.hypot(np.degrees(np.arcsin(np.clip(np.abs(along), 0, 1))), np.maximum(round_it - self.spread[k], 0))
        for n in np.flatnonzero(~edge):                                      # how far off the nearest way between a tip's faces is
            mix, miss = nnls(self.around[j[n]][1].T, way[n])
            out[n] = np.degrees(np.arcsin(min(miss, 1))) if mix.any() else 180
        return out


def pairs_within(tree, center, radius):
    """Every point of the tree within radius of each center, a few centers at a time: (which centers, which points)."""
    count = tree.query_ball_point(center, radius, return_length=True, workers=-1)
    some = np.flatnonzero(count)
    if not len(some):
        return
    for part in np.array_split(some, int(count.sum() // 5_000_000) + 1):
        if len(part):
            i = np.repeat(part, count[part])
            yield i, np.fromiter(chain.from_iterable(tree.query_ball_point(center[part], radius, workers=-1)), int, len(i))


def thin_points(tris, least):
    """Every sampled point where the material is thinner than least: (points, outward normals, thickness, the area each stands
    for, which is 0 for the tip of an inside corner). The thickness is known only between folds; it is inf where a surface
    faces the point, to be measured if it is wanted, and nan where only the room is too small."""
    limit = least - SLACK
    if not limit > SLACK:
        raise ValueError(f"a least wall of {least:g} mm cannot be measured")
    spacing = least / FINE
    pts, normal, area = sample(tris, spacing)
    tree, thick = cKDTree(pts), np.full(len(pts), np.inf)
    opposite, one_sided, faced = np.cos(np.radians(FACING)), np.zeros(len(pts), bool), np.zeros(len(pts), bool)
    center, radius = pts - normal * limit / 2, limit / 2 - SLACK
    for i, j in pairs_within(tree, center, radius):
        toward = np.einsum("ij,ij->i", normal[i], normal[j])
        faced[i[toward < -opposite]] = True
    folds, extra = Folds(tris, spacing), []
    if len(folds.pts):
        for i, j in pairs_within(cKDTree(folds.pts), center, radius):
            far = folds.off(j, -normal[i]) < FACING
            i, j = i[far], j[far]
            depth = np.linalg.norm(pts[i] - folds.pts[j], axis=1)
            one_sided[i[~faced[i]]] = True                          # the groove's own sides do not count as the web's
            np.minimum.at(thick, i, depth)
            tips = np.flatnonzero(j >= folds.edges)
            for t in np.unique(j[tips]):
                n = tips[j[tips] == t]
                n = n[depth[n].argmin()]
                extra.append((folds.pts[t], min(depth[n], straight_through(tris, folds.pts[t], -normal[i[n]])), 0.0))
        # two folds, one from each side
        pairs = cKDTree(folds.pts).query_pairs(limit, output_type="ndarray")
        if len(pairs):
            across = folds.pts[pairs[:, 1]] - folds.pts[pairs[:, 0]]
            gap = np.linalg.norm(across, axis=1)
            pairs, across, gap = pairs[gap > 1e-6], across[gap > 1e-6], gap[gap > 1e-6]
            across /= gap[:, None]
            lean = folds.off(pairs[:, 0], -across)
            near = lean < FACING
            near[near] = lean[near] + folds.off(pairs[near, 1], across[near]) < FACING      # both together, as two faces would
            for (m, n), g in zip(pairs[near], gap[near]):
                extra.append(((folds.pts[m] + folds.pts[n]) / 2, g, least * (folds.run[m] + folds.run[n]) / 2))
    area = np.where(one_sided, 2 * area, area)
    fits = tree.query_ball_point(center, ROOM * limit / 2, return_length=True, workers=-1) == 0
    if fits.any():
        reach = cKDTree(center[fits]).query(pts, workers=-1)[0] - limit / 2
    else:
        reach = np.full(len(pts), np.inf)
    thick[np.isinf(thick) & ~faced & (reach > FAR * least)] = np.nan
    thin = faced | ~np.isinf(thick)
    more = [np.array(x, float) for x in zip(*extra)] if extra else (np.empty((0, 3)), np.empty(0), np.empty(0))
    return (np.vstack([pts[thin], more[0]]), np.vstack([normal[thin], np.zeros_like(more[0])]),
            np.concatenate([thick[thin], more[1]]), np.concatenate([area[thin], more[2]]))


def straight_through(tris, point, normal):
    """How far a line straight in from a point on the surface runs before it comes out, if it comes out through a surface that
    faces the point (inf if not)."""
    a, b, c = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    side = np.cross(-normal, c)
    det = np.einsum("ij,ij->i", b, side)
    with np.errstate(divide="ignore", invalid="ignore"):
        from_a = point - a
        u = np.einsum("ij,ij->i", from_a, side) / det
        turn = np.cross(from_a, b)
        v = turn @ -normal / det
        way = np.einsum("ij,ij->i", c, turn) / det
        hit = np.flatnonzero((u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (way > 1e-4))
    if not len(hit):
        return np.inf
    first = hit[way[hit].argmin()]
    out = np.cross(b[first], c[first])
    return way[first] if out @ normal < -np.cos(np.radians(FACING)) * np.linalg.norm(out) else np.inf


def spots(tris, least, spot=None):
    """The thin places, worst first: dicts with the least thickness (nan: too narrow every way for a ball), the area, both
    sides together, where the thinnest point is, and the box around it all. spot is the least area that counts, in mm^2."""
    pts, normal, thick, area = thin_points(tris, least)
    if not len(pts):
        return []
    # points belong to one place when they stand in the same cell, or in cells that touch
    cell, mine = np.unique(np.floor(pts / least).astype(np.int64), axis=0, return_inverse=True)
    pairs = cKDTree(cell).query_pairs(1.5, p=np.inf, output_type="ndarray")
    n = len(cell)
    _, label = connected_components(coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n)), directed=False)
    label = label[mine.reshape(-1)]
    out = []
    order = np.argsort(label, kind="stable")
    for group in np.split(order, np.flatnonzero(np.diff(label[order])) + 1):
        total = area[group].sum()
        if (area[group] == 0).any():                         # the nearer a tip is to breaking through, the less the ball
            total = max(total, least ** 2)                   # shows of it; it counts all the same
        if total >= (SPOT * least ** 2 if spot is None else spot):
            wall = group[np.isinf(thick[group])]
            for i in wall[np.unique(np.linspace(0, len(wall) - 1, LINES).astype(int))] if len(wall) else ():
                thick[i] = straight_through(tris, pts[i], normal[i])
            p, t = pts[group], np.where(thick[group] < least, thick[group], np.inf)
            if len(wall) and np.isinf(t).all():
                t[np.flatnonzero(group == wall[0])] = least              # nowhere thin straight through, but slantwise
            out.append(dict(thick=float(t.min()) if np.isfinite(t.min()) else float("nan"), area=float(total),
                            at=p[t.argmin()], low=p.min(0), high=p.max(0)))
    return sorted(out, key=lambda s: s["thick"] if s["thick"] == s["thick"] else least)


def faults(tris, least, known=(), spot=None):
    """Thin walls, as strings. known lists places already looked at and accepted, each ((x, y, z), radius, thickness, why): a
    thin spot wholly inside one, and no thinner than was accepted, is let pass. One that is no longer there is a fault, so the
    list cannot outlive its reasons."""
    if not len(tris):
        return ["no triangles to measure"]
    if np.einsum("ij,ij->", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])) <= 0:
        return ["the mesh is inside out, so its walls cannot be measured"]
    out, used = [], set()
    for s in spots(tris, least, spot):
        thick = s["thick"] if s["thick"] == s["thick"] else 0.0
        fine = [i for i, (at, radius, agreed, _) in enumerate(known) if thick >= agreed - SLACK
                and np.linalg.norm(np.maximum(abs(s["low"] - at), abs(s["high"] - at))) <= radius]
        used.update(fine)
        if not fine:
            what = f"a wall about {thick:.2f} thick" if thick else "a pin or strut"
            out.append(f"{what}, under {least:g}, at ({s['at'][0]:.1f}, {s['at'][1]:.1f}, {s['at'][2]:.1f}), {s['area']:.1f} mm^2 of it")
    return out + [f"nothing thin at {tuple(at)} as accepted any more: take it off the list, or look again ({why})"
                  for i, (at, _, _, why) in enumerate(known) if i not in used]


def main(args):
    from mesh_check import read_stl
    failed = 0
    for path in args[1:]:
        try:
            found = faults(read_stl(path), float(args[0]))
        except (OSError, ValueError) as e:
            found = [str(e)]
        print(("  ✗ " if found else "  ✓ ") + f"walls of {Path(path).name}, least {args[0]}" + (": " + "; ".join(found) if found else ""))
        failed += bool(found)
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: walls.py LEAST_MM FILE.stl ...")
    sys.exit(main(sys.argv[1:]))
