from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .config import MODEL_DIR, RAW_EXTENSIONS
from .onnx_face import OnnxFaceDetector

try:
    import rawpy
except Exception:  # pragma: no cover
    rawpy = None

FACE_BLUR_THRESHOLD = 70.0
EYE_BLUR_THRESHOLD = 55.0

_FACE_CASCADE = cv2.CascadeClassifier(
    str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
)
_FACE_CASCADE_ALT = cv2.CascadeClassifier(
    str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_alt2.xml")
)
_FACE_CASCADE_PROFILE = cv2.CascadeClassifier(
    str(Path(cv2.data.haarcascades) / "haarcascade_profileface.xml")
)
_EYE_CASCADE = cv2.CascadeClassifier(
    str(Path(cv2.data.haarcascades) / "haarcascade_eye_tree_eyeglasses.xml")
)
_EYE_CASCADE_BASIC = cv2.CascadeClassifier(
    str(Path(cv2.data.haarcascades) / "haarcascade_eye.xml")
)

_ONNX_FACE_MODEL = MODEL_DIR / "retinaface_mobilenet.onnx"
_ONNX_FACE_DETECTOR: OnnxFaceDetector | None = None
_ONNX_FACE_INIT_DONE = False


def _load_raw_preview_rgb(src: Path) -> np.ndarray | None:
    if rawpy is None:
        return None
    try:
        with rawpy.imread(str(src)) as raw:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                img = Image.open(BytesIO(thumb.data)).convert("RGB")
                return np.array(img)
            if thumb.format == rawpy.ThumbFormat.BITMAP:
                return thumb.data
    except Exception:
        return None
    return None


def load_image_bgr(path: str) -> np.ndarray | None:
    src = Path(path)
    if not src.exists():
        return None

    if src.suffix.lower() in RAW_EXTENSIONS:
        rgb = _load_raw_preview_rgb(src)
        if rgb is None:
            return None
        if rgb.dtype != np.uint8:
            rgb = np.clip(rgb, 0, 255).astype(np.uint8)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    image = cv2.imread(str(src), cv2.IMREAD_COLOR)
    return image


def blur_variance(gray: np.ndarray) -> float:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _safe_roi(gray: np.ndarray, x: int, y: int, w: int, h: int) -> np.ndarray | None:
    h_img, w_img = gray.shape[:2]
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(w_img, x + w)
    y2 = min(h_img, y + h)
    if x2 <= x1 or y2 <= y1:
        return None
    roi = gray[y1:y2, x1:x2]
    if roi.size == 0:
        return None
    return roi


def _onnx_retinaface_detect(
    bgr: np.ndarray,
) -> tuple[bool, tuple[int, int, int, int] | None, list[tuple[int, int]]]:
    global _ONNX_FACE_DETECTOR, _ONNX_FACE_INIT_DONE

    if not _ONNX_FACE_INIT_DONE:
        _ONNX_FACE_INIT_DONE = True
        if _ONNX_FACE_MODEL.exists():
            try:
                _ONNX_FACE_DETECTOR = OnnxFaceDetector(_ONNX_FACE_MODEL)
            except Exception:
                _ONNX_FACE_DETECTOR = None

    if _ONNX_FACE_DETECTOR is None:
        return False, None, []

    try:
        bbox, eye_points = _ONNX_FACE_DETECTOR.detect_largest_face(bgr)
    except Exception:
        return False, None, []

    if bbox is None:
        return False, None, []
    return True, bbox, eye_points


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ax2, ay2 = ax + aw, ay + ah
    bx2, by2 = bx + bw, by + bh
    ix1, iy1 = max(ax, bx), max(ay, by)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
    inter = iw * ih
    union = aw * ah + bw * bh - inter
    if union <= 0:
        return 0.0
    return inter / float(union)


def _collect_face_candidates(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    candidates: list[tuple[int, int, int, int]] = []
    detectors = [_FACE_CASCADE, _FACE_CASCADE_ALT, _FACE_CASCADE_PROFILE]

    eq = cv2.equalizeHist(gray)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    variants = [gray, eq, clahe]

    for variant in variants:
        for det in detectors:
            if det.empty():
                continue
            for scale_factor, min_neighbors in ((1.1, 5), (1.06, 4)):
                found = det.detectMultiScale(
                    variant,
                    scaleFactor=scale_factor,
                    minNeighbors=min_neighbors,
                    minSize=(40, 40),
                )
                for (x, y, w, h) in found:
                    candidates.append((int(x), int(y), int(w), int(h)))

    if candidates:
        return candidates

    up = cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_LINEAR)
    for det in detectors:
        if det.empty():
            continue
        found = det.detectMultiScale(up, scaleFactor=1.08, minNeighbors=4, minSize=(60, 60))
        for (x, y, w, h) in found:
            candidates.append((int(x / 1.5), int(y / 1.5), int(w / 1.5), int(h / 1.5)))
    return candidates


def _dedupe_faces(candidates: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    if not candidates:
        return []
    sorted_boxes = sorted(candidates, key=lambda b: b[2] * b[3], reverse=True)
    kept: list[tuple[int, int, int, int]] = []
    for box in sorted_boxes:
        if all(_iou(box, k) < 0.35 for k in kept):
            kept.append(box)
    return kept


def analyze_face_eye_blur(path: str) -> dict[str, float | int | bool]:
    image = load_image_bgr(path)
    if image is None:
        return {
            "rating": 1,
            "score": 1.0,
            "face_detected": False,
            "face_blur": False,
            "eye_blur": False,
            "face_blur_value": 0.0,
            "eye_blur_value": 0.0,
        }

    max_edge = 1600
    h, w = image.shape[:2]
    scale = min(1.0, max_edge / float(max(h, w)))
    if scale < 1.0:
        image = cv2.resize(image, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    rf_detected, rf_bbox, rf_eyes = _onnx_retinaface_detect(image)
    if rf_detected and rf_bbox is not None:
        x, y, fw, fh = rf_bbox
        face_roi = _safe_roi(gray, x, y, fw, fh)
        face_blur_value = blur_variance(face_roi) if face_roi is not None else 0.0
        face_blur = face_blur_value < FACE_BLUR_THRESHOLD

        eye_blur_values: list[float] = []
        patch = max(10, int(min(fw, fh) * 0.12))
        for ex, ey in rf_eyes[:2]:
            eye_roi = _safe_roi(gray, ex - patch // 2, ey - patch // 2, patch, patch)
            if eye_roi is not None:
                eye_blur_values.append(blur_variance(eye_roi))

        if len(eye_blur_values) == 0:
            eye_area = _safe_roi(gray, x, y, fw, int(fh * 0.65))
            if eye_area is not None:
                eh, ew = eye_area.shape[:2]
                left_eye_guess = _safe_roi(eye_area, int(ew * 0.10), int(eh * 0.15), int(ew * 0.33), int(eh * 0.55))
                right_eye_guess = _safe_roi(eye_area, int(ew * 0.57), int(eh * 0.15), int(ew * 0.33), int(eh * 0.55))
                if left_eye_guess is not None:
                    eye_blur_values.append(blur_variance(left_eye_guess))
                if right_eye_guess is not None:
                    eye_blur_values.append(blur_variance(right_eye_guess))

        eye_blur_value = min(eye_blur_values) if eye_blur_values else 0.0
        eye_blur = eye_blur_value < EYE_BLUR_THRESHOLD

        failed = face_blur or eye_blur
        rating = 0 if failed else 1
        score = 0.0 if failed else 1.0
        return {
            "rating": rating,
            "score": score,
            "face_detected": True,
            "face_blur": face_blur,
            "eye_blur": eye_blur,
            "face_blur_value": round(face_blur_value, 4),
            "eye_blur_value": round(eye_blur_value, 4),
        }

    face_candidates = _collect_face_candidates(gray)
    faces = _dedupe_faces(face_candidates)
    if len(faces) == 0:
        return {
            "rating": 1,
            "score": 1.0,
            "face_detected": False,
            "face_blur": False,
            "eye_blur": False,
            "face_blur_value": 0.0,
            "eye_blur_value": 0.0,
        }

    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
    face_roi = _safe_roi(gray, int(x), int(y), int(fw), int(fh))
    face_blur_value = blur_variance(face_roi) if face_roi is not None else 0.0
    face_blur = face_blur_value < FACE_BLUR_THRESHOLD

    eye_area = _safe_roi(gray, int(x), int(y), int(fw), int(fh * 0.65))
    eye_blur_values: list[float] = []
    if eye_area is not None:
        eyes_a = _EYE_CASCADE.detectMultiScale(
            eye_area, scaleFactor=1.05, minNeighbors=4, minSize=(16, 16)
        )
        eyes_b = _EYE_CASCADE_BASIC.detectMultiScale(
            eye_area, scaleFactor=1.05, minNeighbors=4, minSize=(16, 16)
        )

        eye_boxes = [(int(ex), int(ey), int(ew), int(eh)) for ex, ey, ew, eh in eyes_a]
        eye_boxes.extend((int(ex), int(ey), int(ew), int(eh)) for ex, ey, ew, eh in eyes_b)
        eye_boxes = _dedupe_faces(eye_boxes)

        for ex, ey, ew, eh in eye_boxes[:2]:
            eye_roi = _safe_roi(eye_area, ex, ey, ew, eh)
            if eye_roi is not None:
                eye_blur_values.append(blur_variance(eye_roi))

    if len(eye_blur_values) == 0 and eye_area is not None:
        eh, ew = eye_area.shape[:2]
        left_eye_guess = _safe_roi(eye_area, int(ew * 0.10), int(eh * 0.15), int(ew * 0.33), int(eh * 0.55))
        right_eye_guess = _safe_roi(eye_area, int(ew * 0.57), int(eh * 0.15), int(ew * 0.33), int(eh * 0.55))
        if left_eye_guess is not None:
            eye_blur_values.append(blur_variance(left_eye_guess))
        if right_eye_guess is not None:
            eye_blur_values.append(blur_variance(right_eye_guess))

    if len(eye_blur_values) == 0 and eye_area is not None:
        eye_blur_values.append(blur_variance(eye_area))

    eye_blur_value = min(eye_blur_values) if eye_blur_values else 0.0
    eye_blur = eye_blur_value < EYE_BLUR_THRESHOLD

    failed = face_blur or eye_blur
    rating = 0 if failed else 1
    score = 0.0 if failed else 1.0

    return {
        "rating": rating,
        "score": score,
        "face_detected": True,
        "face_blur": face_blur,
        "eye_blur": eye_blur,
        "face_blur_value": round(face_blur_value, 4),
        "eye_blur_value": round(eye_blur_value, 4),
    }
