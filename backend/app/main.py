from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import THUMB_DIR
from .db import Base, engine, get_db
from .models import FileLocation, Folder, Photo, ScanJob
from .schemas import (
    FolderCreate,
    FolderOut,
    PurgeRatingsRequest,
    PhotoCard,
    PhotoDetail,
    PhotosResponse,
    RatingUpdate,
    ScanCreate,
    ScanJobOut,
)
from .services import ensure_thumbnail, list_photos, purge_ratings, start_scan_job


Base.metadata.create_all(bind=engine)


def _ensure_photo_columns() -> None:
    required_columns = {
        "face_detected": "ALTER TABLE photos ADD COLUMN face_detected BOOLEAN NOT NULL DEFAULT 0",
        "face_blur": "ALTER TABLE photos ADD COLUMN face_blur BOOLEAN NOT NULL DEFAULT 0",
        "eye_blur": "ALTER TABLE photos ADD COLUMN eye_blur BOOLEAN NOT NULL DEFAULT 0",
        "face_blur_value": "ALTER TABLE photos ADD COLUMN face_blur_value FLOAT NOT NULL DEFAULT 0",
        "eye_blur_value": "ALTER TABLE photos ADD COLUMN eye_blur_value FLOAT NOT NULL DEFAULT 0",
    }
    with engine.begin() as conn:
        rows = conn.execute(text("PRAGMA table_info(photos)")).all()
        existing = {row[1] for row in rows}
        for col, ddl in required_columns.items():
            if col not in existing:
                conn.execute(text(ddl))


_ensure_photo_columns()

app = FastAPI(title="Photo Rating Local App", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/folders", response_model=list[FolderOut])
def get_folders(db: Session = Depends(get_db)) -> list[Folder]:
    return db.scalars(select(Folder).order_by(Folder.created_at.desc())).all()


@app.post("/api/folders", response_model=FolderOut)
def create_folder(payload: FolderCreate, db: Session = Depends(get_db)) -> Folder:
    folder_path = Path(payload.path).expanduser().resolve()
    if not folder_path.exists() or not folder_path.is_dir():
        raise HTTPException(status_code=400, detail="Folder path does not exist or is not a directory")

    existing = db.scalar(select(Folder).where(Folder.path == str(folder_path)))
    if existing is not None:
        return existing

    folder = Folder(path=str(folder_path))
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


@app.post("/api/scan", response_model=ScanJobOut)
def create_scan(payload: ScanCreate, db: Session = Depends(get_db)) -> ScanJob:
    try:
        job_id = start_scan_job(payload.folder_id, force_rescore=payload.force_rescore)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    job = db.get(ScanJob, job_id)
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to create scan job")
    return job


@app.get("/api/scan/{job_id}", response_model=ScanJobOut)
def get_scan(job_id: int, db: Session = Depends(get_db)) -> ScanJob:
    job = db.get(ScanJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Scan job not found")
    return job


@app.get("/api/photos", response_model=PhotosResponse)
def get_photos(
    folder_id: int | None = Query(default=None),
    raw_only: bool = Query(default=False),
    rating: int | None = Query(default=None, ge=0, le=5),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PhotosResponse:
    rows, total = list_photos(db, folder_id, raw_only, rating, limit, offset)
    items: list[PhotoCard] = []
    for loc, photo in rows:
        ensure_thumbnail(loc.path, loc.id)
        items.append(
            PhotoCard(
                photo_id=photo.id,
                location_id=loc.id,
                folder_id=loc.folder_id,
                path=loc.path,
                basename=Path(loc.path).name,
                ext=loc.ext,
                is_raw=loc.is_raw,
                rating_final=photo.rating_final,
                score_mock=photo.score_mock,
                status=photo.status,
                thumbnail_url=f"/api/photos/{loc.id}/thumbnail",
            )
        )
    return PhotosResponse(items=items, total=total, offset=offset, limit=limit)


@app.get("/api/photos/{location_id}", response_model=PhotoDetail)
def get_photo_detail(location_id: int, db: Session = Depends(get_db)) -> PhotoDetail:
    row = db.execute(
        select(FileLocation, Photo).join(Photo, FileLocation.photo_id == Photo.id).where(FileLocation.id == location_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    loc, photo = row
    return PhotoDetail(
        photo_id=photo.id,
        location_id=loc.id,
        path=loc.path,
        size_bytes=loc.size_bytes,
        mtime_ns=loc.mtime_ns,
        rating_auto=photo.rating_auto,
        rating_manual=photo.rating_manual,
        rating_final=photo.rating_final,
        score_mock=photo.score_mock,
        status=photo.status,
        face_detected=photo.face_detected,
        face_blur=photo.face_blur,
        eye_blur=photo.eye_blur,
        face_blur_value=photo.face_blur_value,
        eye_blur_value=photo.eye_blur_value,
        preview_url=f"/api/photos/{loc.id}/preview",
    )


@app.patch("/api/photos/{location_id}/rating", response_model=PhotoDetail)
def set_rating(location_id: int, payload: RatingUpdate, db: Session = Depends(get_db)) -> PhotoDetail:
    row = db.execute(
        select(FileLocation, Photo).join(Photo, FileLocation.photo_id == Photo.id).where(FileLocation.id == location_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    loc, photo = row

    photo.rating_manual = payload.rating_manual
    photo.rating_final = payload.rating_manual
    db.commit()
    db.refresh(photo)
    return PhotoDetail(
        photo_id=photo.id,
        location_id=loc.id,
        path=loc.path,
        size_bytes=loc.size_bytes,
        mtime_ns=loc.mtime_ns,
        rating_auto=photo.rating_auto,
        rating_manual=photo.rating_manual,
        rating_final=photo.rating_final,
        score_mock=photo.score_mock,
        status=photo.status,
        face_detected=photo.face_detected,
        face_blur=photo.face_blur,
        eye_blur=photo.eye_blur,
        face_blur_value=photo.face_blur_value,
        eye_blur_value=photo.eye_blur_value,
        preview_url=f"/api/photos/{loc.id}/preview",
    )


@app.post("/api/ratings/purge")
def purge_all_ratings(payload: PurgeRatingsRequest, db: Session = Depends(get_db)) -> dict[str, int]:
    updated = purge_ratings(db, payload.folder_id)
    return {"updated": updated}


@app.get("/api/photos/{location_id}/thumbnail")
def get_thumbnail(location_id: int, db: Session = Depends(get_db)) -> FileResponse:
    loc = db.get(FileLocation, location_id)
    if loc is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    thumb = ensure_thumbnail(loc.path, loc.id)
    return FileResponse(path=thumb)


@app.get("/api/photos/{location_id}/preview")
def get_preview(location_id: int, db: Session = Depends(get_db)) -> FileResponse:
    loc = db.get(FileLocation, location_id)
    if loc is None:
        raise HTTPException(status_code=404, detail="Photo not found")

    src = Path(loc.path)
    if src.exists() and not loc.is_raw:
        return FileResponse(path=src)

    thumb = THUMB_DIR / f"{loc.id}.jpg"
    if not thumb.exists():
        thumb = ensure_thumbnail(loc.path, loc.id)
    return FileResponse(path=thumb)
