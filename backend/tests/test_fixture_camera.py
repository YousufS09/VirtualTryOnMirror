"""TEST-ONLY fixture camera: serves the public-domain fixture as mirrored frames; off unless the env var is set."""
from pathlib import Path

import cv2
import numpy as np

from mirror_service import app as app_mod
from mirror_service.camera import Camera, FixtureCamera

FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "nasa_chari_full_length.jpg"


def test_fixture_camera_serves_mirrored_fresh_frames():
    cam = FixtureCamera(str(FIXTURE), fps=1000)
    cam.start()
    s1, f1 = cam.wait_newer(0)
    s2, f2 = cam.wait_newer(s1)
    assert (s1, s2) == (1, 2) and f1.shape[1] == 960
    assert f1 is not f2  # fresh array per frame
    src = cv2.imread(str(FIXTURE))
    src = cv2.resize(src, (960, round(src.shape[0] * 960 / src.shape[1])), interpolation=cv2.INTER_AREA)
    assert np.array_equal(f1, cv2.flip(src, 1))
    cam.stop()
    assert not cam.is_running()
    assert cam.wait_newer(s2)[1] is None


def test_fixture_camera_reports_unreadable_file(tmp_path):
    cam = FixtureCamera(str(tmp_path / "missing.jpg"))
    assert cam.error


def test_real_camera_is_the_default(monkeypatch):
    monkeypatch.setattr(app_mod, "FIXTURE_IMAGE", None)
    assert type(app_mod._new_camera()) is Camera
