"""Custom body-measurement algorithms (B-2 spike).

Everything here is project code: Open3D and trimesh are not measurement
solutions. The core primitive is an exact plane section of a triangle mesh,
chained into closed loops by mesh topology, plus a tape-measure model
(convex-hull perimeter of the loop, i.e. a tape pulled taut over concavities).

Geometry is in metres. Results are reported in centimetres by `measure_body`.
Frame convention: `up` is the body's vertical axis (Anny: +Z), feet at min.

Definitions (ISO 8559-1-inspired, adapted to a nude synthetic body in
A-pose; documented in README):
  height          stature: top of head to sole, along `up`
  chest_girth     max horizontal torso girth in the band 1.5-12 cm below the armpit
  waist_girth     min horizontal torso girth between chest level and hip joint + 5 cm
  hip_girth       max horizontal torso girth between crotch + 1 cm and hip joint + 10 cm
  inseam          crotch height above the sole
  shoulder_width  horizontal distance between left and right acromion points
  arm_length      acromion -> elbow joint -> wrist joint (sum of segment lengths), left arm
  neck_girth      min girth perpendicular to the neck axis, middle 60 % of neck01->head
  wrist_girth     min girth perpendicular to the forearm axis, 0-4 cm proximal to the wrist joint, left
"""
from __future__ import annotations

import dataclasses

import numpy as np
from scipy.spatial import ConvexHull

# --------------------------------------------------------------------------
# Plane sections
# --------------------------------------------------------------------------


@dataclasses.dataclass
class Mesh:
    vertices: np.ndarray  # (V,3) float64
    faces: np.ndarray  # (F,3) int64

    def __post_init__(self):
        self.vertices = np.asarray(self.vertices, dtype=np.float64)
        self.faces = np.asarray(self.faces, dtype=np.int64)


def largest_component(vertices: np.ndarray, faces: np.ndarray) -> Mesh:
    """Keep the face-connected component with most faces (drops eyes, teeth)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    V = len(vertices)
    f = faces
    rows = np.concatenate([f[:, 0], f[:, 1], f[:, 2]])
    cols = np.concatenate([f[:, 1], f[:, 2], f[:, 0]])
    g = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(V, V))
    _, labels = connected_components(g, directed=False)
    face_lab = labels[f[:, 0]]
    best = np.bincount(face_lab).argmax()
    keep_f = f[face_lab == best]
    used = np.unique(keep_f)
    remap = -np.ones(V, dtype=np.int64)
    remap[used] = np.arange(len(used))
    return Mesh(vertices[used], remap[keep_f])


def plane_basis(normal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    n = normal / np.linalg.norm(normal)
    a = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(n, a)
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    return u, v


def section_loops(mesh: Mesh, origin, normal) -> list[np.ndarray]:
    """Exact plane/mesh intersection as a list of closed 3D polylines (K,3).

    Crossing points live on mesh edges; segments are chained through shared
    edges, so loops follow mesh topology (no distance-based merging).
    Open chains (only possible on non-watertight meshes) are dropped.
    """
    origin = np.asarray(origin, dtype=np.float64)
    normal = np.asarray(normal, dtype=np.float64)
    normal = normal / np.linalg.norm(normal)
    V, F = mesh.vertices, mesh.faces
    d = (V - origin) @ normal
    # Nudge exact zeros so that no vertex lies on the plane (degenerate case).
    d = np.where(np.abs(d) < 1e-12, 1e-12, d)
    s = d[F] > 0  # (F,3)
    cross = s.any(1) & ~s.all(1)
    fi = np.nonzero(cross)[0]
    if len(fi) == 0:
        return []
    Fc = F[fi]
    sc = s[fi]
    # For each crossing face, the two edges whose endpoints differ in sign.
    edges = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        edges.append(sc[:, a] != sc[:, b])
    E = np.stack(edges, 1)  # (Fc,3) exactly two True per row
    pairs = np.array([(0, 1), (1, 2), (2, 0)])
    idx = np.argsort(~E, axis=1, kind="stable")[:, :2]  # the two crossing edges
    ea = Fc[np.arange(len(Fc))[:, None], pairs[idx][..., 0]]
    eb = Fc[np.arange(len(Fc))[:, None], pairs[idx][..., 1]]
    lo = np.minimum(ea, eb)
    hi = np.maximum(ea, eb)
    nV = len(V)
    keys = lo * nV + hi  # (Fc,2) edge keys
    # Crossing point per edge key
    uk, inv = np.unique(keys.ravel(), return_inverse=True)
    klo, khi = uk // nV, uk % nV
    t = d[klo] / (d[klo] - d[khi])
    P = V[klo] + t[:, None] * (V[khi] - V[klo])
    seg = inv.reshape(-1, 2)  # segments between crossing points
    # Adjacency: each crossing point has degree 2 on a watertight mesh.
    nP = len(uk)
    nbr = -np.ones((nP, 2), dtype=np.int64)
    cnt = np.zeros(nP, dtype=np.int64)
    for a, b in seg:
        if cnt[a] < 2:
            nbr[a, cnt[a]] = b
            cnt[a] += 1
        if cnt[b] < 2:
            nbr[b, cnt[b]] = a
            cnt[b] += 1
    visited = np.zeros(nP, dtype=bool)
    loops = []
    for start in range(nP):
        if visited[start] or cnt[start] != 2:
            continue
        loop = [start]
        visited[start] = True
        prev, cur = start, nbr[start, 0]
        closed = False
        while cur >= 0 and not visited[cur]:
            visited[cur] = True
            loop.append(cur)
            if cnt[cur] != 2:
                break
            nxt = nbr[cur, 0] if nbr[cur, 0] != prev else nbr[cur, 1]
            prev, cur = cur, nxt
        if cur == start:
            closed = True
        if closed and len(loop) >= 3:
            loops.append(P[np.array(loop)])
    return loops


def to_plane_2d(points: np.ndarray, origin, normal) -> np.ndarray:
    u, v = plane_basis(np.asarray(normal, dtype=np.float64))
    q = points - np.asarray(origin, dtype=np.float64)
    return np.stack([q @ u, q @ v], axis=-1)


def point_in_polygon(pt: np.ndarray, poly: np.ndarray) -> bool:
    x, y = pt
    xs, ys = poly[:, 0], poly[:, 1]
    xs2, ys2 = np.roll(xs, -1), np.roll(ys, -1)
    cond = (ys > y) != (ys2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xint = xs + (y - ys) * (xs2 - xs) / (ys2 - ys)
    return bool(np.count_nonzero(cond & (x < xint)) % 2)


def polyline_length(loop: np.ndarray) -> float:
    return float(np.linalg.norm(np.roll(loop, -1, 0) - loop, axis=1).sum())


def hull_perimeter_2d(pts2d: np.ndarray) -> float:
    if len(pts2d) < 3:
        return 0.0
    return float(ConvexHull(pts2d).area)  # in 2D, `area` is the perimeter


def girth(mesh: Mesh, origin, normal, inside_point=None, tape: str = "hull") -> tuple[float, np.ndarray | None]:
    """Girth of the section loop that contains `inside_point` (default: origin).

    tape="hull": convex-hull perimeter (taut tape); tape="loop": exact loop length.
    Returns (length_m, loop) or (nan, None) if no loop encloses the point.
    """
    origin = np.asarray(origin, dtype=np.float64)
    ip = origin if inside_point is None else np.asarray(inside_point, dtype=np.float64)
    loops = section_loops(mesh, origin, normal)
    if not loops:
        return float("nan"), None
    p2 = to_plane_2d(ip[None], origin, normal)[0]
    for lp in loops:
        q = to_plane_2d(lp, origin, normal)
        if point_in_polygon(p2, q):
            L = hull_perimeter_2d(q) if tape == "hull" else polyline_length(lp)
            return L, lp
    return float("nan"), None


# --------------------------------------------------------------------------
# Body measurements
# --------------------------------------------------------------------------

UP = np.array([0.0, 0.0, 1.0])


def _hgirth(mesh: Mesh, z: float, centre_xy) -> tuple[float, np.ndarray | None]:
    o = np.array([centre_xy[0], centre_xy[1], z])
    return girth(mesh, o, UP)


def _scan(fn, lo: float, hi: float, step: float):
    zs = np.arange(lo, hi + 1e-9, step)
    vals = np.array([fn(z) for z in zs])
    return zs, vals


def find_crotch_z(mesh: Mesh, centre_xy, z_lo: float, z_hi: float, tol: float = 5e-4) -> float:
    """Lowest z where the mid-sagittal point (centre_xy) lies inside the torso section."""

    def inside(z):
        g, _ = _hgirth(mesh, z, centre_xy)
        return np.isfinite(g)

    lo, hi = z_lo, z_hi
    if inside(lo) or not inside(hi):
        return float("nan")
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if inside(mid):
            hi = mid
        else:
            lo = mid
    return hi


def find_armpit_z(mesh: Mesh, centre_xy, shoulder_half_width: float, z_lo: float, z_hi: float, tol: float = 5e-4) -> float:
    """Highest z where the torso section is still separate from the arms.

    Merged = the torso loop reaches beyond 90 % of the shoulder-joint half width.
    """

    def separate(z):
        g, lp = _hgirth(mesh, z, centre_xy)
        if lp is None:
            return False
        return np.abs(lp[:, 0] - centre_xy[0]).max() < 0.9 * shoulder_half_width

    lo, hi = z_lo, z_hi
    if not separate(lo) or separate(hi):
        return float("nan")
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if separate(mid):
            lo = mid
        else:
            hi = mid
    return lo


def acromion_point(mesh: Mesh, shoulder_joint: np.ndarray, dx: float = 0.01, dy: float = 0.025) -> np.ndarray:
    """Skin point vertically above the shoulder (gleno-humeral) joint centre.

    Highest vertex in a thin column (|dx| < 1 cm laterally, |dy| < 2.5 cm
    front/back) above the joint. A wider search drifts medially up the
    trapezius slope and under-reads shoulder width.
    """
    # Exact surface points: section with the sagittal plane x = x_joint, keep the
    # part above the joint within +-dy front/back, take the highest point.
    # (Vertex-based columns can be empty on sparse regions of the mesh.)
    del dx
    loops = section_loops(mesh, shoulder_joint, np.array([1.0, 0.0, 0.0]))
    pts = np.vstack(loops) if loops else np.empty((0, 3))
    sel = pts[(np.abs(pts[:, 1] - shoulder_joint[1]) < dy) & (pts[:, 2] > shoulder_joint[2])]
    if len(sel) == 0:
        return shoulder_joint + np.array([0.0, 0.0, 0.05])
    return sel[np.argmax(sel[:, 2])]


def axis_min_girth(mesh: Mesh, a: np.ndarray, b: np.ndarray, t0: float, t1: float, step: float) -> float:
    """Min girth over planes perpendicular to a->b, at fractions t in [t0,t1]."""
    axis = b - a
    L = np.linalg.norm(axis)
    n = axis / L
    ts = np.arange(t0, t1 + 1e-9, step / L)
    best = float("nan")
    for t in ts:
        o = a + t * axis
        g, _ = girth(mesh, o, n)
        if np.isfinite(g) and (not np.isfinite(best) or g < best):
            best = g
    return best


def measure_body(mesh: Mesh, bones: dict[str, np.ndarray], step: float = 0.002) -> dict[str, float]:
    """All target measurements in centimetres. `step` = scan resolution in metres."""
    V = mesh.vertices
    z_min, z_max = V[:, 2].min(), V[:, 2].max()
    pelvis = bones["root"] if "root" in bones else bones["pelvis.L"]
    hipL, hipR = bones["upperleg01.L"], bones["upperleg01.R"]
    hip_z = 0.5 * (hipL[2] + hipR[2])
    centre_xy = np.array([0.5 * (hipL[0] + hipR[0]), pelvis[1]])
    shL, shR = bones["upperarm01.L"], bones["upperarm01.R"]
    sh_half = 0.5 * abs(shL[0] - shR[0])
    sh_z = 0.5 * (shL[2] + shR[2])
    knee_z = 0.5 * (bones["lowerleg01.L"][2] + bones["lowerleg01.R"][2])
    # Torso centre for upper slices: midpoint of spine bones' y.
    torso_xy = np.array([centre_xy[0], bones["spine03"][1]])

    out = {"height": (z_max - z_min) * 100}

    fallbacks = []
    crotch = find_crotch_z(mesh, centre_xy, knee_z, hip_z + 0.05)
    if not np.isfinite(crotch):
        # Thighs touching down to the knee: proportional fallback (from the mean Anny body).
        crotch = hip_z - 0.217 * (sh_z - hip_z)
        fallbacks.append("crotch")
    out["inseam"] = (crotch - z_min) * 100

    armpit = find_armpit_z(mesh, torso_xy, sh_half, hip_z + 0.15, sh_z + 0.05)
    if not np.isfinite(armpit):
        # Upper arms touching the torso: proportional fallback (from the mean Anny body).
        armpit = hip_z + 0.818 * (sh_z - hip_z)
        fallbacks.append("armpit")

    def hg(z):
        return _hgirth(mesh, z, torso_xy)[0]

    zs, g = _scan(hg, armpit - 0.12, armpit - 0.015, step)
    chest_i = np.nanargmax(g)
    out["chest_girth"] = g[chest_i] * 100
    chest_z = zs[chest_i]

    zs, g = _scan(hg, hip_z + 0.05, chest_z, step)
    out["waist_girth"] = np.nanmin(g) * 100

    zs, g = _scan(lambda z: _hgirth(mesh, z, centre_xy)[0], crotch + 0.01, hip_z + 0.10, step)
    out["hip_girth"] = np.nanmax(g) * 100

    acL = acromion_point(mesh, shL)
    acR = acromion_point(mesh, shR)
    out["shoulder_width"] = np.linalg.norm((acL - acR)[:2]) * 100

    elbow, wrist = bones["lowerarm01.L"], bones["wrist.L"]
    out["arm_length"] = (np.linalg.norm(acL - elbow) + np.linalg.norm(elbow - wrist)) * 100

    neck_a, neck_b = bones["neck01"], bones["head"]
    out["neck_girth"] = axis_min_girth(mesh, neck_a, neck_b, 0.2, 0.8, step) * 100

    fa = bones["lowerarm01.L"]
    L = np.linalg.norm(wrist - fa)
    out["wrist_girth"] = axis_min_girth(mesh, fa, wrist, 1.0 - 0.04 / L, 1.0, step) * 100

    out["_fallbacks"] = fallbacks
    out["_levels_m"] = {"crotch_z": crotch, "armpit_z": armpit, "chest_z": chest_z, "hip_joint_z": hip_z}
    return out


MEASUREMENT_NAMES = [
    "height",
    "chest_girth",
    "waist_girth",
    "hip_girth",
    "inseam",
    "shoulder_width",
    "arm_length",
    "neck_girth",
    "wrist_girth",
]
