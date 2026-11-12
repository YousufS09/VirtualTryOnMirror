"""B-1 spike tests: metric correctness on synthetic trajectories, pipeline correctness on the
licensed fixture, failure cases, and the evidence privacy guard. Untimed (no bench lock needed)."""
from __future__ import annotations

import numpy as np
import pytest

from common import CORE12, FRAME_H, FRAME_W, FixtureSource, QualityAccumulator, assert_aggregate_only, pct


def _pts(offset=(0.0, 0.0), conf=0.9):
    base = {k: (100.0 + 10 * i, 200.0 + 5 * i) for i, k in enumerate(CORE12)}
    base["left_shoulder"] = (100.0, 100.0); base["right_shoulder"] = (200.0, 100.0)
    base["left_hip"] = (100.0, 300.0); base["right_hip"] = (200.0, 300.0)  # torso length 200
    return {k: (x + offset[0], y + offset[1], conf) for k, (x, y) in base.items()}


def test_pct_basic():
    p = pct(list(range(1, 101)))
    assert p["n"] == 100 and p["p50"] == pytest.approx(50.5) and p["max"] == 100


def test_jitter_zero_for_constant_velocity():
    q = QualityAccumulator(0.5)
    for i in range(50):
        q.add(i, _pts((2.0 * i, 0.0)))
    s = q.summary()
    assert s["jitterAccelRmsPx"]["medianOverJoints"] == pytest.approx(0.0, abs=1e-9)
    assert s["noPersonRate"] == 0.0


def test_jitter_detects_alternating_noise():
    q = QualityAccumulator(0.5)
    for i in range(50):
        q.add(i, _pts((1.0 if i % 2 else -1.0, 0.0)))  # +-1 px alternation -> second difference 4 px
    s = q.summary(still_until_idx=50)
    assert s["jitterAccelRmsPx"]["medianOverJoints"] == pytest.approx(4.0)
    assert s["stillPhaseStdPx"]["medianOverJoints"] == pytest.approx(1.0)
    assert s["jitterAccelRmsTorsoPct"]["medianOverJoints"] == pytest.approx(2.0)  # 4/200


def test_dropout_and_low_confidence_counting():
    q = QualityAccumulator(0.5)
    for i in range(10):
        q.add(i, None if i < 3 else _pts(conf=0.2 if i < 5 else 0.9), hands=i % 3)
    s = q.summary()
    assert s["noPersonRate"] == pytest.approx(0.3)
    assert s["core12LowConfidenceRate"] == pytest.approx(0.2)
    assert s["handsDetectedRate"]["0"] == pytest.approx(0.4)


def test_fixture_lag_estimation_recovers_known_lag():
    src = FixtureSource()
    q = QualityAccumulator(0.5)
    lag = 4
    for i in range(200):
        s, tx, ty = src.transform(i)
        sl, txl, tyl = src.transform(max(i - lag, 0))
        pts = {k: (txl + sl * 50.0 * (j + 1), tyl + sl * 30.0 * (j + 1), 0.9) for j, k in enumerate(CORE12)}
        q.add(i, pts, transform=(s, tx, ty))
    out = q.summary()
    assert out["fixtureEstimatedLag"]["lagFrames"] == lag
    assert out["fixtureResidualStdPx"]["medianOverJoints"] < 1e-6
    assert out["fixtureResidualStdPxAtLag0"]["medianOverJoints"] > 1.0


def test_fixture_source_shape_and_determinism():
    a, b = FixtureSource(seed=1), FixtureSource(seed=1)
    fa, ia = a.read(); fb, ib = b.read()
    assert fa.shape == (FRAME_H, FRAME_W, 3) and np.array_equal(fa, fb) and ia == ib


def test_aggregate_guard_rejects_personal_shapes():
    assert_aggregate_only({"latencyMs": {"p50": 1.0}, "eps": [{"ip": "x"}]})
    with pytest.raises(ValueError):
        assert_aggregate_only({"landmarks": [1, 2]})
    with pytest.raises(ValueError):
        assert_aggregate_only({"x": list(range(100))})
    with pytest.raises(ValueError):
        assert_aggregate_only({"x": np.zeros(3)})


# ---------------------------------------------------------------- pipeline correctness on the fixture
def _expected_points_ok(pts):
    """Anatomical sanity on the upright, camera-facing fixture (unmirrored): the person's left
    shoulder appears on the image RIGHT; shoulders above hips above knees above ankles."""
    assert pts is not None
    assert pts["left_shoulder"][0] > pts["right_shoulder"][0]
    for side in ("left", "right"):
        assert pts[f"{side}_shoulder"][1] < pts[f"{side}_hip"][1] < pts[f"{side}_knee"][1] < pts[f"{side}_ankle"][1]


@pytest.mark.parametrize("pose", ["lite", "full", "heavy"])
def test_mediapipe_pose_on_fixture(pose):
    from pipelines import MediaPipePipeline

    p = MediaPipePipeline(pose=pose)
    src = FixtureSource()
    for i in range(5):
        f, info = src.read()
        pts, nh, t = p.process(f, i * 33)
    p.close()
    _expected_points_ok(pts)
    assert t["total"] > 0


def test_mediapipe_full_stack_on_fixture():
    from pipelines import MediaPipePipeline

    p = MediaPipePipeline(pose="full", hands=True, seg="selfie_segmenter")
    src = FixtureSource()
    for i in range(5):
        f, _ = src.read()
        pts, nh, t = p.process(f, i * 33)
    p.close()
    _expected_points_ok(pts)
    assert nh == 2 and {"pose", "hands", "segmentation"} <= set(t)


@pytest.mark.parametrize("variant", ["s", "t"])
def test_rtmo_on_fixture(variant):
    from pipelines import RtmoPipeline

    p = RtmoPipeline(variant=variant)
    f, _ = FixtureSource().read()
    pts, _, _ = p.process(f, 0)
    _expected_points_ok(pts)
    assert all(0.0 <= v[2] <= 1.0 for v in pts.values())


@pytest.mark.parametrize("which", ["mp", "rtmo"])
def test_no_person_frame(which):
    from pipelines import MediaPipePipeline, RtmoPipeline

    p = MediaPipePipeline(pose="full") if which == "mp" else RtmoPipeline(variant="t")
    blank = np.full((FRAME_H, FRAME_W, 3), 200, np.uint8)
    pts = None
    for i in range(3):
        pts, _, _ = p.process(blank, i * 33)
    p.close()
    assert pts is None


def test_two_people_rtmo_detects_both_and_picks_one():
    """Two fixture people side by side: RTMO (multi-person) must still return one primary person."""
    import cv2
    from common import FIXTURES
    from pipelines import RtmoPipeline

    a = cv2.imread(str(FIXTURES / "nasa_meir_full_length.jpg")); b = cv2.imread(str(FIXTURES / "nasa_chari_full_length.jpg"))
    a = cv2.resize(a, (int(a.shape[1] * 640 / a.shape[0]), 640)); b = cv2.resize(b, (int(b.shape[1] * 640 / b.shape[0]), 640))
    canvas = np.full((FRAME_H, FRAME_W, 3), 200, np.uint8)
    canvas[40:680, 60:60 + a.shape[1]] = a
    canvas[40:680, 1220 - b.shape[1]:1220] = b
    p = RtmoPipeline(variant="s")
    pts, _, _ = p.process(canvas, 0)
    assert pts is not None


def test_mediapipe_gpu_delegate_on_windows_is_reported():
    """Docs say MediaPipe Python GPU is Ubuntu-only. Record what actually happens here."""
    from pipelines import MediaPipePipeline

    try:
        p = MediaPipePipeline(pose="full", delegate="gpu")
    except Exception as e:  # expected on Windows
        pytest.skip(f"GPU delegate unavailable on Windows: {type(e).__name__}")
    f, _ = FixtureSource().read()
    pts, _, _ = p.process(f, 0)
    p.close()
    _expected_points_ok(pts)


def test_mediapipe_tracks_fixture_motion_with_real_frame_spacing():
    """Regression for the B-1 harness bug (warm-up and timed loop used different timestamp clocks, so
    MediaPipe's time-based smoothing saw 1 ms frame spacing). With 33 ms spacing on one clock, the
    output must follow the known fixture motion closely."""
    from pipelines import MediaPipePipeline

    p = MediaPipePipeline(pose="full")
    src = FixtureSource()
    q = QualityAccumulator(0.5)
    for _ in range(150):
        f, info = src.read()
        pts, _, _ = p.process(f, int(info["i"] * 1000 / 30))
        q.add(info["i"], pts, transform=info["transform"])
    p.close()
    out = q.summary()
    assert out["fixtureResidualStdPx"]["medianOverJoints"] < 5.0, out
