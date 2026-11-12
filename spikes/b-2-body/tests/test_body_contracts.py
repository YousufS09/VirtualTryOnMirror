"""Anny body: licence-safe loading, scaling, measurements and contract validity (synthetic only)."""
from __future__ import annotations

import socket
import sys
import pathlib

import numpy as np
import pytest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import netguard  # noqa: E402
from body import PHENOTYPES, AnnyBody  # noqa: E402
from contract_out import body_model, measurements, validate  # noqa: E402
from fit import floor_align  # noqa: E402
from measure import MEASUREMENT_NAMES, largest_component, measure_body  # noqa: E402


@pytest.fixture(scope="module")
def ab():
    return AnnyBody()


@pytest.fixture(scope="module")
def mean_body(ab):
    return floor_align(ab.make({k: 0.5 for k in PHENOTYPES}))


def test_netguard_blocks_outbound():
    with pytest.raises(netguard.NetworkBlocked):
        socket.create_connection(("download.europe.naverlabs.com", 443), timeout=1)
    with pytest.raises(netguard.NetworkBlocked):
        socket.getaddrinfo("pypi.org", 443)


def test_anny_cache_is_project_local():
    import anny.paths

    p = anny.paths.get_anny_cache_path().resolve()
    assert "b-2-body" in str(p) and "models" in str(p)


def test_no_noncommercial_assets_present():
    import anny.paths

    assert not (anny.paths.get_anny_cache_path() / "noncommercial").exists()


def test_default_topology_and_units(ab, mean_body):
    assert len(mean_body.vertices) == 13718
    H = np.ptp(mean_body.vertices[:, 2])
    assert 1.4 < H < 1.9  # metres
    assert mean_body.vertices[:, 2].min() == pytest.approx(0.0, abs=1e-9)


def test_measurements_scale_linearly(mean_body):
    m1 = measure_body(largest_component(mean_body.vertices, mean_body.faces), mean_body.bones, step=0.005)
    b2 = mean_body.scaled(1.1)
    m2 = measure_body(largest_component(b2.vertices, b2.faces), b2.bones, step=0.0055)
    for k in MEASUREMENT_NAMES:
        assert m2[k] == pytest.approx(1.1 * m1[k], rel=5e-3), k


def test_measurements_plausible_ranges(mean_body):
    m = measure_body(largest_component(mean_body.vertices, mean_body.faces), mean_body.bones, step=0.005)
    assert m["_fallbacks"] == []
    assert m["waist_girth"] < m["chest_girth"] and m["waist_girth"] < m["hip_girth"]
    assert 0.40 < m["inseam"] / m["height"] < 0.52
    assert 0.25 < m["arm_length"] / m["height"] < 0.40
    assert m["wrist_girth"] < m["neck_girth"]


def test_contract_outputs_validate(mean_body):
    m = measure_body(largest_component(mean_body.vertices, mean_body.faces), mean_body.bones, step=0.005)
    unc = {k: 1.0 for k in MEASUREMENT_NAMES}
    bm = body_model(mean_body, m, scale_method="user_height", scale_rel_unc=0.013)
    ms = measurements({k: m[k] for k in MEASUREMENT_NAMES}, unc, scale_method="user_height", scale_rel_unc=0.013)
    assert validate(bm, "body-model.schema.json") == []
    assert validate(ms, "measurements.schema.json") == []
    # camera frame: head above pelvis means smaller y (y down), person in front of camera (z > 0)
    j = {x["name"]: x["position"] for x in bm["skeleton"]["joints"]}
    assert j["head"][1] < j["pelvis"][1]
    assert all(p[2] > 2.0 for p in j.values())
    # person's left appears on the image right (+x) in the unmirrored image
    assert j["left_shoulder"][0] > j["right_shoulder"][0]


def test_contract_rejects_estimates_without_metric_scale(mean_body):
    m = measure_body(largest_component(mean_body.vertices, mean_body.faces), mean_body.bones, step=0.005)
    ms = measurements({k: m[k] for k in MEASUREMENT_NAMES}, {k: 1.0 for k in MEASUREMENT_NAMES},
                      scale_method="user_height", scale_rel_unc=0.013)
    ms["scale"]["metric"] = False
    assert validate(ms, "measurements.schema.json") != []
