import { useEffect, useMemo, useState } from "react";

import {
  createFolder,
  getFolders,
  getPhotoDetail,
  getPhotos,
  getScan,
  purgeRatings,
  previewUrl,
  setRating,
  startScan,
  thumbUrl,
} from "./api";
import type { Folder, PhotoCard, PhotoDetail, ScanJob } from "./types";

export function App() {
  const [folders, setFolders] = useState<Folder[]>([]);
  const [folderInput, setFolderInput] = useState("");
  const [selectedFolderId, setSelectedFolderId] = useState<number | undefined>(undefined);
  const [rawOnly, setRawOnly] = useState(false);
  const [ratingFilter, setRatingFilter] = useState<number | "all">("all");
  const [photos, setPhotos] = useState<PhotoCard[]>([]);
  const [selectedLocationId, setSelectedLocationId] = useState<number | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<PhotoDetail | null>(null);
  const [scanJob, setScanJob] = useState<ScanJob | null>(null);
  const [forceRescore, setForceRescore] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void refreshFolders();
  }, []);

  useEffect(() => {
    if (!selectedFolderId) {
      setPhotos([]);
      return;
    }
    void loadPhotos();
  }, [selectedFolderId, rawOnly, ratingFilter]);

  useEffect(() => {
    if (selectedLocationId == null) {
      setSelectedDetail(null);
      return;
    }
    void getPhotoDetail(selectedLocationId)
      .then(setSelectedDetail)
      .catch((e: Error) => setError(e.message));
  }, [selectedLocationId]);

  useEffect(() => {
    if (!scanJob || (scanJob.status !== "pending" && scanJob.status !== "running")) {
      return;
    }
    const timer = window.setInterval(() => {
      void getScan(scanJob.id)
        .then((job) => {
          setScanJob(job);
          if (job.status === "completed") {
            void loadPhotos();
          }
        })
        .catch((e: Error) => setError(e.message));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [scanJob]);

  async function refreshFolders() {
    const list = await getFolders();
    setFolders(list);
    if (!selectedFolderId && list.length > 0) {
      setSelectedFolderId(list[0].id);
    }
  }

  async function handleAddFolder() {
    if (!folderInput.trim()) return;
    setError(null);
    try {
      const folder = await createFolder(folderInput.trim());
      setFolderInput("");
      await refreshFolders();
      setSelectedFolderId(folder.id);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function handleStartScan() {
    if (!selectedFolderId) return;
    setError(null);
    try {
      const job = await startScan(selectedFolderId, forceRescore);
      setScanJob(job);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function handlePurgeRatings() {
    setError(null);
    try {
      await purgeRatings(selectedFolderId);
      await loadPhotos();
      if (selectedLocationId != null) {
        const detail = await getPhotoDetail(selectedLocationId);
        setSelectedDetail(detail);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function loadPhotos() {
    if (!selectedFolderId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getPhotos({
        folderId: selectedFolderId,
        rawOnly,
        rating: ratingFilter === "all" ? undefined : ratingFilter,
        offset: 0,
        limit: 500,
      });
      setPhotos(data.items);
      if (data.items.length > 0 && selectedLocationId == null) {
        setSelectedLocationId(data.items[0].location_id);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function handleRate(locationId: number, rating: number) {
    setError(null);
    try {
      const detail = await setRating(locationId, rating);
      setSelectedDetail(detail);
      setPhotos((prev) =>
        prev.map((p) =>
          p.location_id === locationId
            ? {
                ...p,
                rating_final: detail.rating_final,
              }
            : p
        )
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const selectedFolder = useMemo(
    () => folders.find((f) => f.id === selectedFolderId) ?? null,
    [folders, selectedFolderId]
  );

  return (
    <div className="app-shell">
      <header className="topbar">
        <h1>Photo Rating Local</h1>
        <div className="folder-row">
          <input
            value={folderInput}
            onChange={(e) => setFolderInput(e.target.value)}
            placeholder="Enter absolute folder path"
          />
          <button onClick={handleAddFolder}>Add Folder</button>
          <select
            value={selectedFolderId ?? ""}
            onChange={(e) => setSelectedFolderId(Number(e.target.value))}
          >
            <option value="" disabled>
              Select folder
            </option>
            {folders.map((folder) => (
              <option key={folder.id} value={folder.id}>
                {folder.path}
              </option>
            ))}
          </select>
          <button disabled={!selectedFolderId} onClick={handleStartScan}>
            Scan Folder
          </button>
          <button disabled={!selectedFolderId} onClick={handlePurgeRatings}>
            Purge Ratings
          </button>
        </div>
        <div className="filters-row">
          <label>
            <input
              type="checkbox"
              checked={forceRescore}
              onChange={(e) => setForceRescore(e.target.checked)}
            />
            Force rescore on scan
          </label>
          <label>
            <input
              type="checkbox"
              checked={rawOnly}
              onChange={(e) => setRawOnly(e.target.checked)}
            />
            RAW only
          </label>
          <label>
            Rating:
            <select
              value={ratingFilter}
              onChange={(e) => {
                const value = e.target.value;
                setRatingFilter(value === "all" ? "all" : Number(value));
              }}
            >
              <option value="all">All</option>
              <option value="0">0</option>
              <option value="1">1</option>
              <option value="2">2</option>
              <option value="3">3</option>
              <option value="4">4</option>
              <option value="5">5</option>
            </select>
          </label>
          {scanJob && (
            <div className="scan-state">
              Scan #{scanJob.id}: {scanJob.status} ({scanJob.processed}/{scanJob.total_found})
            </div>
          )}
        </div>
        {selectedFolder && <p className="selected-folder">Current: {selectedFolder.path}</p>}
        {error && <p className="error">{error}</p>}
      </header>

      <main className="content">
        <section className="grid-panel">
          {loading ? (
            <p className="loading">Loading photos...</p>
          ) : (
            <div className="photo-grid">
              {photos.map((photo) => (
                <button
                  key={photo.location_id}
                  className={`photo-card ${selectedLocationId === photo.location_id ? "selected" : ""}`}
                  onClick={() => setSelectedLocationId(photo.location_id)}
                >
                  <img src={thumbUrl(photo.location_id)} loading="lazy" alt={photo.basename} />
                  <div className="photo-meta">
                    <span title={photo.basename}>{photo.basename}</span>
                    <strong>Rating: {photo.rating_final}</strong>
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>

        <aside className="detail-panel">
          {selectedDetail ? (
            <>
              <img className="preview" src={previewUrl(selectedDetail.location_id)} alt={selectedDetail.path} />
              <div className="detail-meta">
                <p>{selectedDetail.path}</p>
                <p>Size: {(selectedDetail.size_bytes / (1024 * 1024)).toFixed(2)} MB</p>
                <p>Auto score: {selectedDetail.score_mock.toFixed(3)}</p>
                <p>Final rating: {selectedDetail.rating_final}</p>
                <p>Face detected: {selectedDetail.face_detected ? "yes" : "no"}</p>
                {selectedDetail.face_detected ? (
                  <>
                    <p>
                      Face blur: {selectedDetail.face_blur ? "yes" : "no"} ({selectedDetail.face_blur_value.toFixed(2)})
                    </p>
                    <p>
                      Eye blur: {selectedDetail.eye_blur ? "yes" : "no"} ({selectedDetail.eye_blur_value.toFixed(2)})
                    </p>
                  </>
                ) : (
                  <p>Face/Eye blur: n/a (no face detected)</p>
                )}
              </div>
              <div className="rate-row">
                {[0, 1, 2, 3, 4, 5].map((score) => (
                  <button
                    key={score}
                    className={selectedDetail.rating_final === score ? "active" : ""}
                    onClick={() => void handleRate(selectedDetail.location_id, score)}
                  >
                    {score}
                  </button>
                ))}
              </div>
            </>
          ) : (
            <p>Select a photo to inspect details.</p>
          )}
        </aside>
      </main>
    </div>
  );
}
