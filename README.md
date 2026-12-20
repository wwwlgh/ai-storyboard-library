# AI Storyboard Library

A minimal FastAPI starter for an AI storyboard asset library.

## Project structure

```text
ai-storyboard-library/
|-- app/
|   |-- __init__.py
|   |-- main.py
|   `-- static/
|       `-- index.html
|-- .gitignore
|-- README.md
`-- requirements.txt
```

Uploaded images are stored in `uploads/`, and material metadata is stored in
the SQLite database `data/materials.db`. Both local data directories are
excluded from Git. On first startup, legacy records in `materials.json` are
automatically imported into SQLite without changing the JSON file.

## Run locally (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

## Test

In another PowerShell window, check the health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Upload an image (replace the sample path with an existing image):

```powershell
curl.exe -X POST -F "file=@C:\path\to\image.png" -F "title=West Lake at dusk" -F "prompt=quiet cinematic dusk" -F "tags=West Lake,dusk,turning back" http://127.0.0.1:8000/upload
```

The upload endpoint requires a title; prompt and comma-separated tags are
optional. It returns the saved file details and new material record. List all
saved records with:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/materials
```

Use `GET /materials?tag=西湖` to filter materials by tag.

Use `GET /materials/{id}` to view one material by its ID.
Use `DELETE /materials/{id}` to delete one material and its uploaded image.

Start the service and open http://127.0.0.1:8000 to use the frontend page.
