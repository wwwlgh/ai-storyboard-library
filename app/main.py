import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
MATERIALS_FILE = DATA_DIR / "materials.json"
UPLOAD_DIR = PROJECT_DIR / "uploads"
STATIC_DIR = Path(__file__).resolve().parent / "static"


class MaterialRecord(BaseModel):
    id: str
    title: str
    prompt: str
    tags: list[str]
    filename: str
    size: int
    created_at: str


def ensure_materials_file() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not MATERIALS_FILE.exists():
        MATERIALS_FILE.write_text("[]\n", encoding="utf-8")


def read_materials() -> list[MaterialRecord]:
    ensure_materials_file()
    with MATERIALS_FILE.open("r", encoding="utf-8") as materials_file:
        records = json.load(materials_file)
    if not isinstance(records, list):
        raise ValueError("materials.json must contain a JSON list")
    return [MaterialRecord(**record) for record in records]


def write_materials(materials: list[MaterialRecord]) -> None:
    ensure_materials_file()
    serialized = [material.dict() for material in materials]
    MATERIALS_FILE.write_text(
        json.dumps(serialized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    ensure_materials_file()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="AI Storyboard Library", lifespan=lifespan)
app.mount(
    "/uploads",
    StaticFiles(directory=UPLOAD_DIR, check_dir=False),
    name="uploads",
)


@app.get("/", include_in_schema=False)
async def homepage() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/upload")
async def upload_image(
    file: UploadFile = File(...),
    title: str = Form(...),
    prompt: str = Form(""),
    tags: str = Form(""),
) -> dict[str, str | int | list[str]]:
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

    material = MaterialRecord(
        id=uuid4().hex,
        title=title,
        prompt=prompt,
        tags=[tag.strip() for tag in tags.split(",") if tag.strip()],
        filename=filename,
        size=size,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    materials = read_materials()
    materials.append(material)
    write_materials(materials)

    return {
        **material.dict(),
        "filename": filename,
        "size": size,
        "path": str(destination),
    }


@app.get("/materials", response_model=list[MaterialRecord])
async def list_materials(tag: str | None = None) -> list[MaterialRecord]:
    materials = read_materials()
    if tag is None:
        return materials
    normalized_tag = tag.strip()
    return [material for material in materials if normalized_tag in material.tags]


@app.get("/materials/{material_id}", response_model=MaterialRecord)
async def get_material(material_id: str) -> MaterialRecord:
    material = next(
        (item for item in read_materials() if item.id == material_id),
        None,
    )
    if material is None:
        raise HTTPException(
            status_code=404,
            detail=f"Material '{material_id}' not found",
        )
    return material


@app.delete("/materials/{material_id}")
async def delete_material(material_id: str) -> dict[str, str]:
    materials = read_materials()
    material_index = next(
        (index for index, item in enumerate(materials) if item.id == material_id),
        None,
    )
    if material_index is None:
        raise HTTPException(
            status_code=404,
            detail=f"Material '{material_id}' not found",
        )

    material = materials.pop(material_index)
    write_materials(materials)

    image_path = UPLOAD_DIR / material.filename
    try:
        image_path.resolve().relative_to(UPLOAD_DIR.resolve())
    except ValueError:
        pass
    else:
        if image_path.is_file() or image_path.is_symlink():
            image_path.unlink()

    return {"id": material.id, "title": material.title}
