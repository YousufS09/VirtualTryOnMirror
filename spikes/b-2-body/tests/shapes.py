"""Analytic test shapes with closed-form measurements (no external data)."""
from __future__ import annotations

import numpy as np


def prism(poly2d: np.ndarray, z0: float, z1: float) -> tuple[np.ndarray, np.ndarray]:
    """Watertight prism over a simple CCW polygon in the x-y plane, from z0 to z1.

    Caps are triangulated by ear clipping, so non-convex outlines work.
    """
    poly2d = np.asarray(poly2d, dtype=np.float64)
    n = len(poly2d)
    bot = np.c_[poly2d, np.full(n, z0)]
    top = np.c_[poly2d, np.full(n, z1)]
    V = np.vstack([bot, top])
    F = []
    for i in range(n):
        j = (i + 1) % n
        F.append([i, j, n + j])
        F.append([i, n + j, n + i])
    for a, b, c in ear_clip(poly2d):
        F.append([c, b, a])  # bottom faces down
        F.append([n + a, n + b, n + c])  # top faces up
    return V, np.array(F, dtype=np.int64)


def ear_clip(poly: np.ndarray) -> list[tuple[int, int, int]]:
    idx = list(range(len(poly)))
    tris = []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        return cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0

    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if cross(a, b, c) <= 0:
                continue
            if any(inside(poly[m], a, b, c) for m in idx if m not in (i0, i1, i2)):
                continue
            tris.append((i0, i1, i2))
            idx.pop(k)
            break
    tris.append(tuple(idx))
    return tris


def circle(r: float, n: int, a: float | None = None, b: float | None = None) -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.c_[(a or r) * np.cos(t), (b or r) * np.sin(t)]


def cylinder(r: float, h: float, n: int = 256, a=None, b=None):
    return prism(circle(r, n, a, b), 0.0, h)


def star(r_out: float, r_in: float, k: int) -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, 2 * k, endpoint=False)
    r = np.where(np.arange(2 * k) % 2 == 0, r_out, r_in)
    return np.c_[r * np.cos(t), r * np.sin(t)]


def inverted_u(leg_w: float, gap: float, crotch_z: float, top_z: float, depth: float):
    """Two legs joined above `crotch_z` (front view outline extruded in depth).

    Built in x-z, extruded along y: returns a watertight mesh with the crotch
    (lowest point between the legs) exactly at crotch_z.
    """
    W = 2 * leg_w + gap
    x0 = -W / 2
    outline = np.array([
        [x0, 0.0], [x0 + leg_w, 0.0], [x0 + leg_w, crotch_z], [x0 + leg_w + gap, crotch_z],
        [x0 + leg_w + gap, 0.0], [x0 + W, 0.0], [x0 + W, top_z], [x0, top_z],
    ])
    V, F = prism(outline, -depth / 2, depth / 2)
    # prism is in (x, y=outline_y, z=extrusion); swap to (x, y=extrusion, z=outline_y)
    V = V[:, [0, 2, 1]]
    F = F[:, [0, 2, 1]]  # keep outward orientation after the axis swap
    return V, F
