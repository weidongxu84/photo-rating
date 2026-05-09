from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort


class OnnxFaceDetector:
    def __init__(self, model_path: Path) -> None:
        self.model_path = model_path
        self.session = ort.InferenceSession(str(model_path), providers=self._providers())
        self.input_name = self.session.get_inputs()[0].name
        input_shape = self.session.get_inputs()[0].shape
        self.input_h = int(input_shape[2]) if isinstance(input_shape[2], int) else 640
        self.input_w = int(input_shape[3]) if isinstance(input_shape[3], int) else 640

    @staticmethod
    def _providers() -> list[str]:
        available = set(ort.get_available_providers())
        ordered = [
            "CUDAExecutionProvider",
            "DmlExecutionProvider",
            "CPUExecutionProvider",
        ]
        return [p for p in ordered if p in available] or ["CPUExecutionProvider"]

    def detect_largest_face(self, bgr: np.ndarray) -> tuple[tuple[int, int, int, int] | None, list[tuple[int, int]]]:
        h, w = bgr.shape[:2]
        resized = cv2.resize(bgr, (self.input_w, self.input_h), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32)
        inp = np.transpose(rgb, (2, 0, 1))[None, ...]

        outputs = self.session.run(None, {self.input_name: inp})
        if len(outputs) < 2:
            return None, []

        # Assumes common RetinaFace layout: boxes [1,N,4], scores [1,N,2], landmarks [1,N,10]
        boxes = outputs[0][0]
        scores = outputs[1][0]
        landmarks = outputs[2][0] if len(outputs) > 2 else None

        conf = scores[:, 1] if scores.ndim == 2 and scores.shape[1] > 1 else scores.reshape(-1)
        keep = np.where(conf > 0.5)[0]
        if keep.size == 0:
            return None, []

        best_idx = max(keep, key=lambda i: (boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1]))
        x1, y1, x2, y2 = boxes[best_idx]

        sx = w / float(self.input_w)
        sy = h / float(self.input_h)

        bx1 = int(max(0, min(w - 1, x1 * sx)))
        by1 = int(max(0, min(h - 1, y1 * sy)))
        bx2 = int(max(0, min(w - 1, x2 * sx)))
        by2 = int(max(0, min(h - 1, y2 * sy)))
        bw = max(1, bx2 - bx1)
        bh = max(1, by2 - by1)

        eye_points: list[tuple[int, int]] = []
        if landmarks is not None and landmarks.shape[1] >= 10:
            lm = landmarks[best_idx]
            # Common order: right_eye, left_eye, nose, mouth_right, mouth_left
            rx, ry, lx, ly = lm[0], lm[1], lm[2], lm[3]
            eye_points.append((int(max(0, min(w - 1, rx * sx))), int(max(0, min(h - 1, ry * sy)))))
            eye_points.append((int(max(0, min(w - 1, lx * sx))), int(max(0, min(h - 1, ly * sy)))))

        return (bx1, by1, bw, bh), eye_points
