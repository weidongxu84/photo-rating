from pathlib import Path

import requests


MODEL_URL = (
    "https://huggingface.co/vidyamdeveloper/retinaface-onnx/resolve/main/"
    "retinaface_standard_conversion.onnx"
)


def main() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    model_dir = backend_dir / "data" / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    out = model_dir / "retinaface_mobilenet.onnx"

    print(f"Downloading model to {out} ...")
    with requests.get(MODEL_URL, stream=True, timeout=120) as res:
        res.raise_for_status()
        with out.open("wb") as f:
            for chunk in res.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    print("Done")


if __name__ == "__main__":
    main()
