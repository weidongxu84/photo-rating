import type { Folder, PhotoDetail, PhotosResponse, ScanJob } from "./types";

const API_BASE = "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
    },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return (await res.json()) as T;
}

export function getFolders(): Promise<Folder[]> {
  return request<Folder[]>("/api/folders");
}

export function createFolder(path: string): Promise<Folder> {
  return request<Folder>("/api/folders", {
    method: "POST",
    body: JSON.stringify({ path }),
  });
}

export function startScan(folderId: number, forceRescore = false): Promise<ScanJob> {
  return request<ScanJob>("/api/scan", {
    method: "POST",
    body: JSON.stringify({ folder_id: folderId, force_rescore: forceRescore }),
  });
}

export function getScan(jobId: number): Promise<ScanJob> {
  return request<ScanJob>(`/api/scan/${jobId}`);
}

export function getPhotos(params: {
  folderId?: number;
  rawOnly?: boolean;
  rating?: number;
  offset?: number;
  limit?: number;
}): Promise<PhotosResponse> {
  const search = new URLSearchParams();
  if (params.folderId !== undefined) search.set("folder_id", String(params.folderId));
  if (params.rawOnly !== undefined) search.set("raw_only", String(params.rawOnly));
  if (params.rating !== undefined) search.set("rating", String(params.rating));
  search.set("offset", String(params.offset ?? 0));
  search.set("limit", String(params.limit ?? 200));
  return request<PhotosResponse>(`/api/photos?${search.toString()}`);
}

export function getPhotoDetail(locationId: number): Promise<PhotoDetail> {
  return request<PhotoDetail>(`/api/photos/${locationId}`);
}

export function setRating(locationId: number, rating: number): Promise<PhotoDetail> {
  return request<PhotoDetail>(`/api/photos/${locationId}/rating`, {
    method: "PATCH",
    body: JSON.stringify({ rating_manual: rating }),
  });
}

export function purgeRatings(folderId?: number): Promise<{ updated: number }> {
  return request<{ updated: number }>("/api/ratings/purge", {
    method: "POST",
    body: JSON.stringify({ folder_id: folderId }),
  });
}

export function thumbUrl(locationId: number): string {
  return `${API_BASE}/api/photos/${locationId}/thumbnail`;
}

export function previewUrl(locationId: number): string {
  return `${API_BASE}/api/photos/${locationId}/preview`;
}
