from __future__ import annotations

import os
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

from fastapi import FastAPI, Request, UploadFile, File
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.state import ensure_dirs, load_state, save_state
from app.reporting import generate_report

# Ensure required directories exist before mounting static paths
ensure_dirs()

app = FastAPI(title="Test Report Admin")

# Static and reports
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/reports", StaticFiles(directory="data/reports"), name="reports")

templates = Jinja2Templates(directory="app/templates")


def _redir(msg: str) -> RedirectResponse:
    return RedirectResponse(url=f"/?msg={urllib.parse.quote(msg)}", status_code=303)


@app.get("/")
async def index(request: Request):
    ensure_dirs()
    state = load_state()

    # List reports
    reports_dir = Path("data/reports")
    report_files: List[Path] = sorted(
        [p for p in reports_dir.glob("*.html") if p.is_file()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    reports: List[Dict[str, Any]] = [
        {
            "name": p.name,
            "mtime": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for p in report_files
    ]

    # Last upload info
    last_upload_path = state.get("last_upload_path")
    last_upload_name = None
    last_upload_mtime = None
    if last_upload_path and Path(last_upload_path).exists():
        p = Path(last_upload_path)
        last_upload_name = p.name
        last_upload_mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")

    msg = request.query_params.get("msg")

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "state": state,
            "reports": reports,
            "msg": msg,
            "last_upload_name": last_upload_name,
            "last_upload_mtime": last_upload_mtime,
        },
    )


@app.post("/settings")
async def save_settings(request: Request):
    form = await request.form()
    delimiter_key = str(form.get("delimiter", "comma")).lower()
    delimiter_map = {"comma": ",", "semicolon": ";", "tab": "\t"}
    delimiter = delimiter_map.get(delimiter_key, ",")

    encoding = str(form.get("encoding", "utf-8")) or "utf-8"
    has_header = form.get("has_header") is not None

    state = load_state()
    state["settings"] = {
        "delimiter": delimiter,
        "encoding": encoding,
        "has_header": has_header,
    }
    save_state(state)
    return _redir("Settings saved")


@app.post("/upload")
async def upload_csv(file: UploadFile = File(...)):
    ensure_dirs()
    state = load_state()

    # Save uploaded file
    uploads_dir = Path("data/uploads")
    uploads_dir.mkdir(parents=True, exist_ok=True)

    original_name = Path(file.filename or "data.csv").name
    safe_name = original_name.replace(" ", "_")
    out_path = uploads_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{safe_name}"

    content = await file.read()
    out_path.write_bytes(content)

    # Update state
    state["last_upload_path"] = str(out_path)
    save_state(state)

    return _redir(f"Uploaded: {original_name}")


@app.post("/generate")
async def generate():
    state = load_state()
    csv_path = state.get("last_upload_path")
    if not csv_path or not Path(csv_path).exists():
        return _redir("No CSV uploaded yet")

    try:
        report_path = generate_report(csv_path, state.get("settings", {}))
        name = Path(report_path).name
        return _redir(f"Report generated: {name}")
    except Exception as e:
        return _redir(f"Error: {e}")

