# Photo Rating Local (MVP)

Local-first photo browsing and mock-rating app with FastAPI backend and React frontend.

## What is implemented

- Register local folders in backend
- Start folder scan jobs (recursive)
- Index image/RAW paths with `size + mtime_ns` quick identity
- Auto-score with face/eye blur rule (`0` if face/eye blurry, else `1`)
- Browse thumbnails in browser UI
- View photo details and update manual rating
- Purge ratings for repeated testing

## Project structure

- `backend/` FastAPI + SQLite
- `frontend/` React + Vite + TypeScript

## Backend setup

1. Create and activate a Python virtual environment.
2. Install dependencies:

```bash
pip install -r backend/requirements.txt
```

3. Start API server:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Run this command from `backend/` directory.

4. Download RetinaFace ONNX model (optional but recommended):

```bash
python scripts/download_retinaface_model.py
```

## Frontend setup

1. Install Node dependencies:

```bash
npm install
```

2. Start dev server:

```bash
npm run dev
```

Run these commands from `frontend/` directory.

## Usage

1. Open `http://127.0.0.1:5173`
2. Add an absolute folder path
3. Select the folder and click **Scan Folder**
4. Browse thumbnails and apply rating (0-5)

## Notes

- RAW files use embedded preview extraction when available.
- Current auto rating is binary for testing: `0` on blur fail, `1` otherwise.
- Face detection prefers ONNX RetinaFace when model exists at `backend/data/models/retinaface_mobilenet.onnx`, with OpenCV cascade fallback.
