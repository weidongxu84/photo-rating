from datetime import datetime

from pydantic import BaseModel, Field


class FolderCreate(BaseModel):
    path: str


class FolderOut(BaseModel):
    id: int
    path: str
    created_at: datetime

    class Config:
        from_attributes = True


class ScanCreate(BaseModel):
    folder_id: int
    force_rescore: bool = False


class ScanJobOut(BaseModel):
    id: int
    folder_id: int
    status: str
    total_found: int
    processed: int
    message: str | None

    class Config:
        from_attributes = True


class PhotoCard(BaseModel):
    photo_id: int
    location_id: int
    folder_id: int
    path: str
    basename: str
    ext: str
    is_raw: bool
    rating_final: int
    score_mock: float
    status: str
    thumbnail_url: str


class PhotosResponse(BaseModel):
    items: list[PhotoCard]
    total: int
    offset: int
    limit: int


class PhotoDetail(BaseModel):
    photo_id: int
    location_id: int
    path: str
    size_bytes: int
    mtime_ns: int
    rating_auto: int
    rating_manual: int | None
    rating_final: int
    score_mock: float
    status: str
    face_detected: bool
    face_blur: bool
    eye_blur: bool
    face_blur_value: float
    eye_blur_value: float
    preview_url: str


class RatingUpdate(BaseModel):
    rating_manual: int = Field(ge=0, le=5)


class PurgeRatingsRequest(BaseModel):
    folder_id: int | None = None
