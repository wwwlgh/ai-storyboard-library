# AI Storyboard Library

A minimal FastAPI starter for an AI storyboard asset library.

## Project structure

```text
ai-storyboard-library/
|-- app/
|   |-- __init__.py
|   `-- main.py
|-- .gitignore
|-- README.md
`-- requirements.txt
```

Uploaded images are stored in the local `uploads/` directory, which is created
when the first file is uploaded and is excluded from Git.

## Run locally (Windows PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

## Test

In another PowerShell window, check the health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Upload an image (replace the sample path with an existing image):

```powershell
curl.exe -X POST -F "file=@C:\path\to\image.png" http://127.0.0.1:8000/upload
```

The upload endpoint accepts files whose content type starts with `image/` and
returns the generated filename, byte size, and local save path.
