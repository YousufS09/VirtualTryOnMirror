"""B-1 spike: perception pipelines (MediaPipe Tasks Python, RTMO-s via ONNX Runtime).

Each pipeline returns, per frame and IN MEMORY ONLY:
  pts:    {core joint name: (x_px, y_px, confidence)} in unmirrored capture-frame pixels, or None
  hands:  number of hands detected (or None if hands are not run)
  timings: per-stage durations in ms (convert, pose, hands, segmentation, total)
Nothing is persisted. Output shape mirrors contracts/perception-frame.schema.json (pose2d names,
pixel coordinates, anatomical sides) without wiring the contract.
"""
from __future__ import annotations

import time

import cv2
import numpy as np

from common import CORE12, MODELS

# MediaPipe Pose landmark indices for the shared core joints (person's anatomical side).
MP_INDEX = {
    "left_shoulder": 11, "right_shoulder": 12, "left_elbow": 13, "right_elbow": 14,
    "left_wrist": 15, "right_wrist": 16, "left_hip": 23, "right_hip": 24,
    "left_knee": 25, "right_knee": 26, "left_ankle": 27, "right_ankle": 28,
}
# COCO-17 indices (RTMO).
COCO_INDEX = {
    "left_shoulder": 5, "right_shoulder": 6, "left_elbow": 7, "right_elbow": 8,
    "left_wrist": 9, "right_wrist": 10, "left_hip": 11, "right_hip": 12,
    "left_knee": 13, "right_knee": 14, "left_ankle": 15, "right_ankle": 16,
}


class MediaPipePipeline:
    """MediaPipe Tasks: Pose Landmarker (+ optional Hand Landmarker, + optional selfie Image Segmenter).
    VIDEO running mode (tracking across frames). Face Landmarker is never used (PRIV-05)."""

    conf_threshold = 0.5  # visibility threshold for "low confidence"

    def __init__(self, pose: str = "full", hands: bool = False, seg: str | None = None, delegate: str = "cpu", pose_mask: bool = False):
        from mediapipe.tasks.python.core.base_options import BaseOptions
        from mediapipe.tasks.python.vision import hand_landmarker, image_segmenter, pose_landmarker
        from mediapipe.tasks.python.vision.core.vision_task_running_mode import VisionTaskRunningMode as RM

        d = BaseOptions.Delegate.GPU if delegate == "gpu" else BaseOptions.Delegate.CPU
        self.name = f"mediapipe-python pose_landmarker_{pose}" + (" +hand_landmarker" if hands else "") + (f" +{seg}" if seg else "") + (" +pose_mask" if pose_mask else "")
        self.pose = pose_landmarker.PoseLandmarker.create_from_options(pose_landmarker.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(MODELS / f"pose_landmarker_{pose}.task"), delegate=d),
            running_mode=RM.VIDEO, num_poses=1, output_segmentation_masks=pose_mask))
        self.hands = None
        if hands:
            self.hands = hand_landmarker.HandLandmarker.create_from_options(hand_landmarker.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(MODELS / "hand_landmarker.task"), delegate=d),
                running_mode=RM.VIDEO, num_hands=2))
        self.seg = None
        if seg:
            self.seg = image_segmenter.ImageSegmenter.create_from_options(image_segmenter.ImageSegmenterOptions(
                base_options=BaseOptions(model_asset_path=str(MODELS / f"{seg}.tflite"), delegate=d),
                running_mode=RM.VIDEO, output_confidence_masks=True, output_category_mask=False))
        self._last_ts = -1

    def process(self, bgr: np.ndarray, ts_ms: int):
        import mediapipe as mp

        ts_ms = max(int(ts_ms), self._last_ts + 1)
        self._last_ts = ts_ms
        t = {}
        t0 = time.perf_counter()
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        t1 = time.perf_counter(); t["convert"] = (t1 - t0) * 1e3
        res = self.pose.detect_for_video(img, ts_ms)
        t2 = time.perf_counter(); t["pose"] = (t2 - t1) * 1e3
        h, w = bgr.shape[:2]
        pts = None
        if res.pose_landmarks:
            lm = res.pose_landmarks[0]
            pts = {k: (lm[i].x * w, lm[i].y * h, float(lm[i].visibility if lm[i].visibility is not None else 0.0)) for k, i in MP_INDEX.items()}
        nh = None
        if self.hands is not None:
            hr = self.hands.detect_for_video(img, ts_ms)
            nh = len(hr.hand_landmarks)
            t3 = time.perf_counter(); t["hands"] = (t3 - t2) * 1e3; t2 = t3
        if self.seg is not None:
            sr = self.seg.segment_for_video(img, ts_ms)
            # touch the mask so the work is not lazily skipped; the mask is discarded immediately
            _ = sr.confidence_masks[0].numpy_view().shape if sr.confidence_masks else None
            t3 = time.perf_counter(); t["segmentation"] = (t3 - t2) * 1e3
        t["total"] = (time.perf_counter() - t0) * 1e3
        return pts, nh, t

    def close(self):
        for x in (self.pose, self.hands, self.seg):
            if x is not None:
                x.close()


class RtmoPipeline:
    """RTMO-s (one-stage, body7, 640x640, COCO-17) via ONNX Runtime. Permissive alternative (Apache-2.0)."""

    conf_threshold = 0.3  # keypoint score threshold for "low confidence"

    def __init__(self, provider: str = "cpu", threads: int = 0, variant: str = "s"):
        import onnxruntime as ort

        try:
            ort.disable_telemetry_events()  # SEC-38: disable ORT telemetry at start-up
        except Exception:
            pass
        so = ort.SessionOptions()
        if threads:
            so.intra_op_num_threads = threads
        provs = {"cpu": ["CPUExecutionProvider"], "dml": ["DmlExecutionProvider", "CPUExecutionProvider"]}[provider]
        self.size = {"s": 640, "t": 416}[variant]
        self.sess = ort.InferenceSession(str(MODELS / f"rtmo-{variant}" / "end2end.onnx"), so, providers=provs)
        self.providers = self.sess.get_providers()
        self.name = f"rtmo-{variant} body7 {self.size} onnxruntime[{','.join(self.providers)}]"

    def process(self, bgr: np.ndarray, ts_ms: int):
        t = {}
        t0 = time.perf_counter()
        h, w = bgr.shape[:2]
        r = min(self.size / h, self.size / w)
        nw, nh = int(round(w * r)), int(round(h * r))
        pad = np.full((self.size, self.size, 3), 114, np.uint8)
        pad[:nh, :nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x = pad.transpose(2, 0, 1)[None].astype(np.float32)  # BGR, no normalisation (pipeline.json)
        t1 = time.perf_counter(); t["convert"] = (t1 - t0) * 1e3
        dets, kps = self.sess.run(None, {"input": x})
        t2 = time.perf_counter(); t["pose"] = (t2 - t1) * 1e3
        pts = None
        if dets.shape[1] > 0:
            scores = dets[0, :, 4]
            j = int(np.argmax(scores))
            if scores[j] >= 0.3:
                k = kps[0, j]
                pts = {name: (float(k[i, 0] / r), float(k[i, 1] / r), float(k[i, 2])) for name, i in COCO_INDEX.items()}
        t3 = time.perf_counter(); t["post"] = (t3 - t2) * 1e3
        t["total"] = (t3 - t0) * 1e3
        return pts, None, t

    def close(self):
        self.sess = None


assert set(MP_INDEX) == set(CORE12) == set(COCO_INDEX)
