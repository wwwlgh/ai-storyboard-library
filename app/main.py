import json
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncGenerator, Generator
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
MATERIALS_FILE = DATA_DIR / "materials.json"
DATABASE_FILE = DATA_DIR / "materials.db"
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


@contextmanager
def database_connection() -> Generator[sqlite3.Connection, None, None]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_FILE)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def material_from_row(row: sqlite3.Row) -> MaterialRecord:
    return MaterialRecord(
        id=row["id"],
        title=row["title"],
        prompt=row["prompt"],
        tags=json.loads(row["tags"]),
        filename=row["filename"],
        size=row["size"],
        created_at=row["created_at"],
    )


def initialize_database() -> None:
    with database_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS materials (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                prompt TEXT NOT NULL,
                tags TEXT NOT NULL,
                filename TEXT NOT NULL,
                size INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        count = connection.execute(
            "SELECT COUNT(*) FROM materials"
        ).fetchone()[0]
        if count == 0 and MATERIALS_FILE.exists():
            with MATERIALS_FILE.open("r", encoding="utf-8") as materials_file:
                legacy_records = json.load(materials_file)
            if not isinstance(legacy_records, list):
                raise ValueError("materials.json must contain a JSON list")
            materials = [MaterialRecord(**record) for record in legacy_records]
            connection.executemany(
                """
                INSERT INTO materials
                    (id, title, prompt, tags, filename, size, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        material.id,
                        material.title,
                        material.prompt,
                        json.dumps(material.tags, ensure_ascii=False),
                        material.filename,
                        material.size,
                        material.created_at,
                    )
                    for material in materials
                ],
            )


def insert_material(material: MaterialRecord) -> None:
    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO materials
                (id, title, prompt, tags, filename, size, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                material.id,
                material.title,
                material.prompt,
                json.dumps(material.tags, ensure_ascii=False),
                material.filename,
                material.size,
                material.created_at,
            ),
        )


def read_materials(tag: str | None = None) -> list[MaterialRecord]:
    with database_connection() as connection:
        if tag is None:
            rows = connection.execute(
                "SELECT * FROM materials ORDER BY rowid"
            ).fetchall()
        else:
            exact_tag = json.dumps(tag, ensure_ascii=False)
            rows = connection.execute(
                """
                SELECT * FROM materials
                WHERE instr(tags, ?) > 0
                ORDER BY rowid
                """,
                (exact_tag,),
            ).fetchall()
    return [material_from_row(row) for row in rows]


def find_material(material_id: str) -> MaterialRecord | None:
    with database_connection() as connection:
        row = connection.execute(
            "SELECT * FROM materials WHERE id = ?",
            (material_id,),
        ).fetchone()
    return material_from_row(row) if row is not None else None


def remove_material(material_id: str) -> MaterialRecord | None:
    with database_connection() as connection:
        row = connection.execute(
            "SELECT * FROM materials WHERE id = ?",
            (material_id,),
        ).fetchone()
        if row is None:
            return None
        connection.execute(
            "DELETE FROM materials WHERE id = ?",
            (material_id,),
        )
    return material_from_row(row)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    initialize_database()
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
    insert_material(material)

    return {
        **material.dict(),
        "filename": filename,
        "size": size,
        "path": str(destination),
    }


@app.get("/materials", response_model=list[MaterialRecord])
async def list_materials(tag: str | None = None) -> list[MaterialRecord]:
    normalized_tag = tag.strip() if tag is not None else None
    return read_materials(normalized_tag)


@app.get("/materials/{material_id}", response_model=MaterialRecord)
async def get_material(material_id: str) -> MaterialRecord:
    material = find_material(material_id)
    if material is None:
        raise HTTPException(
            status_code=404,
            detail=f"Material '{material_id}' not found",
        )
    return material


@app.delete("/materials/{material_id}")
async def delete_material(material_id: str) -> dict[str, str]:
    material = remove_material(material_id)
    if material is None:
        raise HTTPException(
            status_code=404,
            detail=f"Material '{material_id}' not found",
        )

    image_path = UPLOAD_DIR / material.filename
    try:
        image_path.resolve().relative_to(UPLOAD_DIR.resolve())
    except ValueError:
        pass
    else:
        if image_path.is_file() or image_path.is_symlink():
            image_path.unlink()

    return {"id": material.id, "title": material.title}
