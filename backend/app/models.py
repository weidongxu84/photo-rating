from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Folder(Base):
    __tablename__ = "folders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    path: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    sha256: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    rating_auto: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rating_manual: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating_final: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_mock: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    face_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    face_blur: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    eye_blur: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    face_blur_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    eye_blur_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String, default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    locations: Mapped[list["FileLocation"]] = relationship("FileLocation", back_populates="photo")


class FileLocation(Base):
    __tablename__ = "file_locations"
    __table_args__ = (UniqueConstraint("path", name="uq_file_locations_path"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    path: Mapped[str] = mapped_column(String, nullable=False)
    folder_id: Mapped[int] = mapped_column(ForeignKey("folders.id"), nullable=False, index=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id"), nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mtime_ns: Mapped[int] = mapped_column(Integer, nullable=False)
    ext: Mapped[str] = mapped_column(String, nullable=False)
    exists_flag: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_raw: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    photo: Mapped[Photo] = relationship("Photo", back_populates="locations")


class ScanJob(Base):
    __tablename__ = "scan_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    folder_id: Mapped[int] = mapped_column(ForeignKey("folders.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, default="pending", nullable=False)
    total_found: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    message: Mapped[str | None] = mapped_column(String, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
