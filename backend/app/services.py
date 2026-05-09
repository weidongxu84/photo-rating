import hashlib
import threading
from datetime import datetime
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .analysis import analyze_face_eye_blur
from .config import IMAGE_EXTENSIONS, RAW_EXTENSIONS, THUMB_DIR
from .db import SessionLocal
from .models import FileLocation, Folder, Photo, ScanJob

try:
    import rawpy
except Exception:  # pragma: no cover
    rawpy = None


SCAN_LOCK = threading.Lock()


def _safe_int_rating_from_seed(seed: str) -> tuple[int, float]:
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()
    value = int(digest[:8], 16) / 0xFFFFFFFF
    score = round(value * 5.0, 3)
    rating = max(0, min(5, int(round(score))))
    return rating, score


def _discover_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            files.append(path)
    return files


def ensure_thumbnail(path: str, location_id: int) -> Path:
    src = Path(path)
    ext = src.suffix.lower()
    out = THUMB_DIR / f"{location_id}.jpg"
    if out.exists() and src.exists() and out.stat().st_mtime_ns >= src.stat().st_mtime_ns:
        if ext in RAW_EXTENSIONS and out.stat().st_size < 10000:
            pass
        else:
            return out

    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if ext in RAW_EXTENSIONS:
            img = _load_raw_preview(src)
            if img is None:
                img = Image.new("RGB", (640, 426), color=(37, 42, 52))
                draw = ImageDraw.Draw(img)
                draw.text((24, 24), f"RAW\n{src.suffix.upper()}", fill=(220, 220, 220))
            img.thumbnail((640, 640))
        else:
            img = Image.open(src).convert("RGB")
            img.thumbnail((640, 640))
        img.save(out, format="JPEG", quality=85)
    except Exception:
        img = Image.new("RGB", (640, 426), color=(80, 40, 40))
        draw = ImageDraw.Draw(img)
        draw.text((24, 24), "Preview unavailable", fill=(255, 235, 235))
        img.save(out, format="JPEG", quality=80)
    return out


def _load_raw_preview(src: Path) -> Image.Image | None:
    if rawpy is None:
        return None
    try:
        with rawpy.imread(str(src)) as raw:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                return Image.open(BytesIO(thumb.data)).convert("RGB")
            if thumb.format == rawpy.ThumbFormat.BITMAP:
                return Image.fromarray(thumb.data).convert("RGB")
    except Exception:
        return None
    return None


def start_scan_job(folder_id: int, force_rescore: bool = False) -> int:
    with SCAN_LOCK:
        db = SessionLocal()
        try:
            folder = db.get(Folder, folder_id)
            if folder is None:
                raise ValueError("Folder not found")

            job = ScanJob(folder_id=folder_id, status="pending", total_found=0, processed=0)
            db.add(job)
            db.commit()
            db.refresh(job)

            thread = threading.Thread(target=_run_scan_job, args=(job.id, force_rescore), daemon=True)
            thread.start()
            return job.id
        finally:
            db.close()


def _run_scan_job(job_id: int, force_rescore: bool = False) -> None:
    db = SessionLocal()
    try:
        job = db.get(ScanJob, job_id)
        if job is None:
            return

        folder = db.get(Folder, job.folder_id)
        if folder is None:
            job.status = "failed"
            job.message = "Folder not found"
            job.finished_at = datetime.utcnow()
            db.commit()
            return

        root = Path(folder.path)
        if not root.exists() or not root.is_dir():
            job.status = "failed"
            job.message = "Folder path is invalid"
            job.finished_at = datetime.utcnow()
            db.commit()
            return

        job.status = "running"
        job.started_at = datetime.utcnow()
        db.commit()

        files = _discover_files(root)
        job.total_found = len(files)
        job.processed = 0
        db.commit()

        seen_paths: set[str] = set()
        for idx, file_path in enumerate(files, start=1):
            stat = file_path.stat()
            full_path = str(file_path.resolve())
            seen_paths.add(full_path)

            loc = db.scalar(select(FileLocation).where(FileLocation.path == full_path))
            if loc is not None:
                unchanged = loc.size_bytes == stat.st_size and loc.mtime_ns == stat.st_mtime_ns
                loc.exists_flag = True
                loc.last_seen_at = datetime.utcnow()
                if not unchanged:
                    loc.size_bytes = stat.st_size
                    loc.mtime_ns = stat.st_mtime_ns
                    loc.ext = file_path.suffix.lower()
                    loc.is_raw = file_path.suffix.lower() in RAW_EXTENSIONS

                if (not unchanged) or force_rescore:
                    result = analyze_face_eye_blur(full_path)
                    photo = loc.photo
                    photo.rating_auto = int(result["rating"])
                    photo.score_mock = float(result["score"])
                    photo.face_detected = bool(result["face_detected"])
                    photo.face_blur = bool(result["face_blur"])
                    photo.eye_blur = bool(result["eye_blur"])
                    photo.face_blur_value = float(result["face_blur_value"])
                    photo.eye_blur_value = float(result["eye_blur_value"])
                    photo.rating_final = (
                        photo.rating_manual if photo.rating_manual is not None else photo.rating_auto
                    )
                    photo.status = "active"
            else:
                result = analyze_face_eye_blur(full_path)
                auto_rating = int(result["rating"])
                photo = Photo(
                    rating_auto=auto_rating,
                    rating_final=auto_rating,
                    score_mock=float(result["score"]),
                    face_detected=bool(result["face_detected"]),
                    face_blur=bool(result["face_blur"]),
                    eye_blur=bool(result["eye_blur"]),
                    face_blur_value=float(result["face_blur_value"]),
                    eye_blur_value=float(result["eye_blur_value"]),
                    status="active",
                )
                db.add(photo)
                db.flush()

                loc = FileLocation(
                    path=full_path,
                    folder_id=folder.id,
                    photo_id=photo.id,
                    size_bytes=stat.st_size,
                    mtime_ns=stat.st_mtime_ns,
                    ext=file_path.suffix.lower(),
                    exists_flag=True,
                    is_raw=file_path.suffix.lower() in RAW_EXTENSIONS,
                    last_seen_at=datetime.utcnow(),
                )
                db.add(loc)

            job.processed = idx
            if idx % 50 == 0:
                db.commit()

        existing_locations = db.scalars(
            select(FileLocation).where(FileLocation.folder_id == folder.id)
        ).all()
        now = datetime.utcnow()
        for loc in existing_locations:
            if loc.path not in seen_paths:
                loc.exists_flag = False
            else:
                loc.last_seen_at = now

        job.status = "completed"
        job.finished_at = now
        job.message = f"Scanned {job.total_found} images"
        db.commit()
    except Exception as exc:
        job = db.get(ScanJob, job_id)
        if job is not None:
            job.status = "failed"
            job.message = str(exc)
            job.finished_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()


def list_photos(
    db: Session,
    folder_id: int | None,
    raw_only: bool,
    rating: int | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[FileLocation, Photo]], int]:
    stmt = select(FileLocation, Photo).join(Photo, FileLocation.photo_id == Photo.id)
    count_stmt = select(func.count(FileLocation.id)).join(Photo, FileLocation.photo_id == Photo.id)

    conditions = [FileLocation.exists_flag.is_(True)]
    if folder_id is not None:
        conditions.append(FileLocation.folder_id == folder_id)
    if raw_only:
        conditions.append(FileLocation.is_raw.is_(True))
    if rating is not None:
        conditions.append(Photo.rating_final == rating)

    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    stmt = stmt.order_by(FileLocation.last_seen_at.desc()).offset(offset).limit(limit)
    rows = db.execute(stmt).all()
    total = db.scalar(count_stmt) or 0
    return rows, total


def purge_ratings(db: Session, folder_id: int | None = None) -> int:
    stmt = select(FileLocation, Photo).join(Photo, FileLocation.photo_id == Photo.id)
    if folder_id is not None:
        stmt = stmt.where(FileLocation.folder_id == folder_id)

    rows = db.execute(stmt).all()
    for _, photo in rows:
        photo.rating_manual = None
        photo.rating_auto = 0
        photo.rating_final = 0
        photo.score_mock = 0.0
        photo.face_detected = False
        photo.face_blur = False
        photo.eye_blur = False
        photo.face_blur_value = 0.0
        photo.eye_blur_value = 0.0
    db.commit()
    return len(rows)
