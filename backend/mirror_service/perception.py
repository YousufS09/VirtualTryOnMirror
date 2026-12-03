"""MediaPipe Pose Landmarker (full) with its person segmentation mask, VIDEO mode, CPU.

Placement per ADR-0009 (as amended 2026-11-12): perception runs in this local Python service.
Face Landmarker is never used (PRIV-05). Results live in memory only.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

MODELS = Path(__file__).resolve().parent.parent / "models"
MASK_W, MASK_H = 160, 90


class Perception:
    def __init__(self, model: Path | None = None):
        from mediapipe.tasks.python.core.base_options import BaseOptions
        from mediapipe.tasks.python.vision import pose_landmarker
        from mediapipe.tasks.python.vision.core.vision_task_running_mode import VisionTaskRunningMode as RM

        path = model or MODELS / "pose_landmarker_full.task"
        self._lm = pose_landmarker.PoseLandmarker.create_from_options(
            pose_landmarker.PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(path), delegate=BaseOptions.Delegate.CPU),
                running_mode=RM.VIDEO,
                num_poses=1,
                output_segmentation_masks=True,
            )
        )
        self._last_ts = -1

    def process(self, rgb: np.ndarray, ts_ms: int) -> tuple[list[list[float]] | None, list[list[float]] | None, bytes]:
        """Returns (pose: 33 x [x, y, z, visibility] normalised, or None;
        world: 33 x [x, y, z] metres, hip-centred, camera-aligned axes, or None;
        mask bytes MASK_W*MASK_H or b"")."""
        import mediapipe as mp

        ts_ms = max(int(ts_ms), self._last_ts + 1)  # VIDEO mode needs strictly increasing timestamps
        self._last_ts = ts_ms
        res = self._lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts_ms)
        if not res.pose_landmarks:
            return None, None, b""
        pose = [
            [round(p.x, 5), round(p.y, 5), round(p.z, 5), round(float(p.visibility or 0.0), 3)]
            for p in res.pose_landmarks[0]
        ]
        world = None
        if res.pose_world_landmarks:
            world = [[round(p.x, 4), round(p.y, 4), round(p.z, 4)] for p in res.pose_world_landmarks[0]]
        mask = b""
        if res.segmentation_masks:
            m = res.segmentation_masks[0].numpy_view()
            m = cv2.resize(m.squeeze(), (MASK_W, MASK_H), interpolation=cv2.INTER_AREA)
            mask = np.clip(m * 255.0, 0, 255).astype(np.uint8).tobytes()
        return pose, world, mask

    closed = False

    def close(self) -> None:
        if not self.closed:
            self._lm.close()
            self.closed = True  # checked by the purge receipt (PRIV-18)
