from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile

app = FastAPI(title="AI Storyboard Library")

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/upload")
async def upload_image(file: UploadFile = File(...)) -> dict[str, str | int]:
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    suffix = Path(file.filename or "").suffix.lower()
    if not suffix[1:].isalnum() or len(suffix) > 10:
        suffix = ""

    filename = f"{uuid4().hex}{suffix}"
    destination = UPLOAD_DIR / filename
    size = 0

    with destination.open("wb") as saved_file:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            saved_file.write(chunk)
            size += len(chunk)

    return {
        "filename": filename,
        "size": size,
        "path": str(destination),
    }
