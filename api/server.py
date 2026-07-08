"""
FastAPI web server for the Project Health Reporting Agent.

Serves a browser UI + REST endpoints for running RAG analysis.

Run:
    python -m api.server

Then open: http://localhost:8000
"""

from __future__ import annotations

import json
import logging
import os
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Project Health Reporting Agent",
    description="RAG-based automated project health assessment",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).parent.parent
SAMPLE_DIR = BASE_DIR / "data" / "sample_projects"
OUTPUTS_DIR = BASE_DIR / "data" / "weekly_outputs"
PPTX_PATH = BASE_DIR / "outputs" / "monthly_presentation.pptx"


# ─────────────────────────────────────────────
# Pydantic models
# ─────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    project_data: dict[str, Any]


# ─────────────────────────────────────────────
# Helper: build LLM client
# ─────────────────────────────────────────────

def _get_llm():
    import sys
    sys.path.insert(0, str(BASE_DIR))
    from agent.llm_client import LLMClient
    return LLMClient()


# ─────────────────────────────────────────────
# REST endpoints
# ─────────────────────────────────────────────

@app.get("/api/projects")
def list_projects():
    """List all available sample project files."""
    files = sorted(SAMPLE_DIR.glob("*.json"))
    projects = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            projects.append({
                "filename": f.name,
                "project_id": data.get("project_id"),
                "project_name": data.get("project_name"),
                "last_updated": data.get("last_updated"),
            })
        except Exception:
            pass
    return {"projects": projects}


@app.get("/api/project/{filename}")
def get_project(filename: str):
    """Return raw JSON for a sample project."""
    path = SAMPLE_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Project file not found")
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


@app.post("/api/analyze")
def analyze_project(req: AnalyzeRequest):
    """
    Run RAG analysis on the provided project dict.
    Returns RAGResult + saves weekly report to disk.
    """
    import sys
    sys.path.insert(0, str(BASE_DIR))
    from agent.rag_engine import RAGEngine
    from agent.report_generator import ReportGenerator

    try:
        llm = _get_llm()
    except ValueError as e:
        raise HTTPException(status_code=500, detail=f"LLM config error: {e}")

    engine = RAGEngine(req.project_data, llm)
    result = engine.evaluate()

    generator = ReportGenerator(output_dir=OUTPUTS_DIR)
    report = generator.generate(result, req.project_data)

    return {
        "project_id": result.project_id,
        "project_name": result.project_name,
        "rag_status": result.status,
        "overall_score": result.score,
        "dimension_scores": result.dimension_scores,
        "reasoning": result.reasoning,
        "flags": result.flags,
        "data_gaps": result.data_gaps,
        "report_saved": f"{result.project_id}_{date.today().isoformat()}.json",
    }


@app.post("/api/analyze-all")
def analyze_all():
    """Run RAG analysis on all sample projects."""
    results = []
    files = sorted(SAMPLE_DIR.glob("*.json"))
    if not files:
        raise HTTPException(status_code=404, detail="No sample projects found")

    try:
        llm = _get_llm()
    except ValueError as e:
        raise HTTPException(status_code=500, detail=f"LLM config error: {e}")

    import sys
    sys.path.insert(0, str(BASE_DIR))
    from agent.rag_engine import RAGEngine
    from agent.report_generator import ReportGenerator

    generator = ReportGenerator(output_dir=OUTPUTS_DIR)

    for f in files:
        try:
            project_data = json.loads(f.read_text(encoding="utf-8"))
            engine = RAGEngine(project_data, llm)
            result = engine.evaluate()
            generator.generate(result, project_data)
            results.append({
                "project_id": result.project_id,
                "project_name": result.project_name,
                "rag_status": result.status,
                "overall_score": result.score,
                "dimension_scores": result.dimension_scores,
                "reasoning": result.reasoning,
                "flags": result.flags,
                "data_gaps": result.data_gaps,
            })
        except Exception as e:
            results.append({
                "project_id": f.stem,
                "error": str(e),
            })

    return {"results": results, "count": len(results)}


@app.get("/api/reports")
def list_reports():
    """List all saved weekly report files."""
    files = sorted(OUTPUTS_DIR.glob("*.json"), reverse=True)
    reports = []
    for f in files:
        if f.name == ".gitkeep":
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            reports.append({
                "filename": f.name,
                "project_id": data.get("project_id"),
                "project_name": data.get("project_name"),
                "report_date": data.get("report_date"),
                "rag_status": data.get("rag_status"),
                "overall_score": data.get("overall_score"),
            })
        except Exception:
            pass
    return {"reports": reports}


@app.get("/api/report/{filename}")
def get_report(filename: str):
    """Return a saved weekly report by filename."""
    path = OUTPUTS_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report not found")
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")))


@app.post("/api/synthesize")
def synthesize():
    """Run monthly synthesis and regenerate the PPTX."""
    import sys
    sys.path.insert(0, str(BASE_DIR))
    from synthesis.monthly_synthesis import run_synthesis
    from synthesis.pptx_generator import build_presentation

    synthesis = run_synthesis(output_dir=OUTPUTS_DIR)
    if not synthesis:
        raise HTTPException(status_code=400, detail="No weekly reports found to synthesise")

    build_presentation(synthesis, output_path=PPTX_PATH)
    return {
        "period": synthesis.get("period"),
        "project_count": synthesis.get("project_count"),
        "rag_distribution": synthesis.get("rag_distribution"),
        "insight_bullets": synthesis.get("insight_bullets"),
        "pptx_saved": str(PPTX_PATH),
    }


@app.get("/api/download/pptx")
def download_pptx():
    """Download the latest monthly presentation."""
    if not PPTX_PATH.exists():
        raise HTTPException(status_code=404, detail="No presentation found — run /api/synthesize first")
    return FileResponse(
        path=str(PPTX_PATH),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename="monthly_presentation.pptx",
    )


@app.get("/api/health")
def health():
    provider = os.getenv("LLM_PROVIDER", "openai")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    key_set = bool(os.getenv("LLM_API_KEY"))
    return {
        "status": "ok",
        "llm_provider": provider,
        "llm_model": model,
        "api_key_configured": key_set,
    }


# ─────────────────────────────────────────────
# Serve dashboard UI
# ─────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def dashboard():
    html_path = Path(__file__).parent / "dashboard.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.server:app", host="0.0.0.0", port=8000, reload=False)
