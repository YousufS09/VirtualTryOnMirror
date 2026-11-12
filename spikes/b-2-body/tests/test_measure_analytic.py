"""Measurement primitives against closed-form answers (synthetic geometry only)."""
from __future__ import annotations

import math
import sys
import pathlib

import numpy as np
import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import netguard  # noqa: E402,F401
from measure import (  # noqa: E402
    Mesh, axis_min_girth, find_crotch_z, girth, largest_component, section_loops,
)
from shapes import cylinder, inverted_u, prism, star  # noqa: E402

Z = np.array([0.0, 0.0, 1.0])


def regular_polygon_perimeter(r, n):
    return 2 * n * r * math.sin(math.pi / n)


@pytest.mark.parametrize("r", [0.05, 0.15, 0.40])
def test_cylinder_girth_exact_polygon(r):
    n = 256
    V, F = cylinder(r, 1.0, n)
    g, lp = girth(Mesh(V, F), [0, 0, 0.37], Z)
    assert g == pytest.approx(regular_polygon_perimeter(r, n), abs=1e-9)
    assert g == pytest.approx(2 * math.pi * r, rel=1e-4)  # 256-gon vs circle
    assert len(lp) == 2 * n  # side quads are split in 2 triangles: each diagonal is crossed too


def test_cylinder_plane_through_vertex_ring_is_handled():
    V, F = cylinder(0.1, 1.0, 64)
    g, _ = girth(Mesh(V, F), [0, 0, 0.0], Z)  # plane exactly on the bottom ring
    assert math.isfinite(g) or math.isnan(g)  # must not crash
    g2, _ = girth(Mesh(V, F), [0, 0, 1e-6], Z)
    assert g2 == pytest.approx(regular_polygon_perimeter(0.1, 64), abs=1e-9)


def test_elliptic_cylinder_ramanujan():
    a, b = 0.16, 0.11  # waist-like ellipse
    V, F = cylinder(1.0, 1.0, 2048, a=a, b=b)
    g, _ = girth(Mesh(V, F), [0, 0, 0.5], Z)
    h = ((a - b) / (a + b)) ** 2
    ram = math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))
    assert g == pytest.approx(ram, rel=2e-6)


def test_box_girth_and_tilted_plane():
    w, d = 0.30, 0.20
    poly = np.array([[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]])
    V, F = prism(poly, 0.0, 1.0)
    g, _ = girth(Mesh(V, F), [0, 0, 0.5], Z)
    assert g == pytest.approx(2 * (w + d), abs=1e-12)
    # Plane tilted by 30 deg about x: depth side stretches by 1/cos(30)
    n = np.array([0.0, math.sin(math.radians(30)), math.cos(math.radians(30))])
    g2, _ = girth(Mesh(V, F), [0, 0, 0.5], n)
    assert g2 == pytest.approx(2 * (w + d / math.cos(math.radians(30))), abs=1e-9)


def test_concave_star_hull_vs_loop():
    r_out, r_in, k = 0.12, 0.06, 7
    V, F = prism(star(r_out, r_in, k), 0.0, 1.0)
    m = Mesh(V, F)
    hull, _ = girth(m, [0, 0, 0.5], Z, tape="hull")
    loop, _ = girth(m, [0, 0, 0.5], Z, tape="loop")
    assert hull == pytest.approx(regular_polygon_perimeter(r_out, k), abs=1e-9)
    edge = math.sqrt(r_out**2 + r_in**2 - 2 * r_out * r_in * math.cos(math.pi / k))
    assert loop == pytest.approx(2 * k * edge, abs=1e-9)
    assert loop > hull  # taut tape bridges concavities


def test_loop_selection_by_inside_point():
    V1, F1 = cylinder(0.05, 1.0, 128)
    V2, F2 = cylinder(0.08, 1.0, 128)
    V2 = V2 + [0.3, 0, 0]
    V = np.vstack([V1, V2])
    F = np.vstack([F1, F2 + len(V1)])
    m = Mesh(V, F)
    assert len(section_loops(m, [0, 0, 0.5], Z)) == 2
    g1, _ = girth(m, [0, 0, 0.5], Z)
    g2, _ = girth(m, [0.3, 0, 0.5], Z)
    gn, _ = girth(m, [0.15, 0, 0.5], Z)  # between the two: inside neither
    assert g1 == pytest.approx(regular_polygon_perimeter(0.05, 128), abs=1e-9)
    assert g2 == pytest.approx(regular_polygon_perimeter(0.08, 128), abs=1e-9)
    assert math.isnan(gn)


def test_largest_component_drops_small_parts():
    V1, F1 = cylinder(0.2, 1.0, 64)
    V2, F2 = cylinder(0.01, 0.02, 8)
    V = np.vstack([V1, V2 + [0, 0, 2]])
    F = np.vstack([F1, F2 + len(V1)])
    m = largest_component(V, F)
    assert len(m.vertices) == len(V1)
    assert len(m.faces) == len(F1)


@pytest.mark.parametrize("tilt_deg", [0, 25, 60])
def test_axis_min_girth_on_tilted_cylinder(tilt_deg):
    r = 0.03  # wrist-like
    V, F = cylinder(r, 0.3, 256)
    t = math.radians(tilt_deg)
    R = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
    V = V @ R.T
    a = R @ np.array([0, 0, 0.0])
    b = R @ np.array([0, 0, 0.3])
    g = axis_min_girth(Mesh(V, F), a, b, 0.2, 0.8, 0.005)
    assert g == pytest.approx(regular_polygon_perimeter(r, 256), abs=1e-9)


def test_crotch_finder_on_inverted_u():
    V, F = inverted_u(leg_w=0.14, gap=0.06, crotch_z=0.78, top_z=1.1, depth=0.2)
    m = Mesh(V, F)
    z = find_crotch_z(m, np.array([0.0, 0.0]), 0.3, 1.0, tol=2e-4)
    assert z == pytest.approx(0.78, abs=3e-4)


def test_girth_scales_linearly():
    V, F = prism(star(0.12, 0.07, 5), 0.0, 1.0)
    g1, _ = girth(Mesh(V, F), [0, 0, 0.5], Z)
    g2, _ = girth(Mesh(V * 1.37, F), [0, 0, 0.5 * 1.37], Z)
    assert g2 == pytest.approx(1.37 * g1, rel=1e-12)
