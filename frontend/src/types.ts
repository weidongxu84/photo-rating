export type Folder = {
  id: number;
  path: string;
  created_at: string;
};

export type ScanJob = {
  id: number;
  folder_id: number;
  status: "pending" | "running" | "completed" | "failed";
  total_found: number;
  processed: number;
  message?: string;
};

export type PhotoCard = {
  photo_id: number;
  location_id: number;
  folder_id: number;
  path: string;
  basename: string;
  ext: string;
  is_raw: boolean;
  rating_final: number;
  score_mock: number;
  status: string;
  thumbnail_url: string;
};

export type PhotosResponse = {
  items: PhotoCard[];
  total: number;
  offset: number;
  limit: number;
};

export type PhotoDetail = {
  photo_id: number;
  location_id: number;
  path: string;
  size_bytes: number;
  mtime_ns: number;
  rating_auto: number;
  rating_manual: number | null;
  rating_final: number;
  score_mock: number;
  status: string;
  face_detected: boolean;
  face_blur: boolean;
  eye_blur: boolean;
  face_blur_value: number;
  eye_blur_value: number;
  preview_url: string;
};
