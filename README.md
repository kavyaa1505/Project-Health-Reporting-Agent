# Project Health Reporting Agent

An automated, LLM-powered project health assessment system that scores projects against a Red-Amber-Green (RAG) framework across five dimensions — schedule, budget, milestones, blockers, and stakeholder sentiment — and produces weekly JSON reports and monthly PowerPoint presentations.

---

## What This System Does

The agent reads structured project data (JSON), scores each project against a defined RAG methodology, generates plain-English executive summaries via an LLM, and persists weekly reports. A monthly synthesis module aggregates all weekly outputs into a professional PPTX presentation for VP-level review.

---

## Setup

### 1. Install dependencies

```bash
cd project-health-agent
pip install -r requirements.txt
```

### 2. Configure environment variables

Copy the table below into a `.env` file or export them in your shell:

| Variable | Required | Default | Example |
|---|---|---|---|
| `LLM_PROVIDER` | No | `openai` | `anthropic`, `groq`, `ollama` |
| `LLM_MODEL` | No | `gpt-4o-mini` | `claude-sonnet-4-5`, `llama3`, `mixtral-8x7b-32768` |
| `LLM_API_KEY` | Yes (except ollama) | — | `sk-...` |
| `LLM_BASE_URL` | Only for ollama | — | `http://localhost:11434/v1` |

**PowerShell:**
```powershell
$env:LLM_PROVIDER = "openai"
$env:LLM_MODEL    = "gpt-4o-mini"
$env:LLM_API_KEY  = "sk-..."
```

**Bash / zsh:**
```bash
export LLM_PROVIDER=openai
export LLM_MODEL=gpt-4o-mini
export LLM_API_KEY=sk-...
```

---

## Usage

All commands are run from the `project-health-agent/` directory.

### Run a single project

```bash
python -m agent.main --project data/sample_projects/project_alpha.json
```

### Run all sample projects

```bash
python -m agent.main --all
```

Output: coloured terminal report + JSON files saved to `data/weekly_outputs/`.

### Start the weekly scheduler

Runs `--all` every Monday at 08:00 local time and writes to `scheduler.log`.

```bash
python -m agent.main --all --schedule weekly
```

**Run as a background process:**

*Windows PowerShell:*
```powershell
Start-Process python -ArgumentList "-m agent.main --all --schedule weekly" -WindowStyle Hidden
```

*Linux / macOS:*
```bash
nohup python -m agent.main --all --schedule weekly > /dev/null 2>&1 &
```

Logs are written to `scheduler.log` in the project root. To stop the scheduler on Windows, use Task Manager or `Stop-Process`.

### Generate the monthly presentation

```bash
python -m synthesis.monthly_synthesis
```

To restrict to a specific month:
```bash
python -m synthesis.monthly_synthesis --month 2025-07
```

Output: `outputs/monthly_presentation.pptx` (7-slide deck).

---

## Project Data Format

Projects are stored as JSON files in `data/sample_projects/`. Example structure:

```json
{
  "project_id": "alpha",
  "project_name": "Client Portal Redesign",
  "start_date": "2025-04-01",
  "end_date": "2025-09-30",
  "budget_planned": 150000,
  "budget_actual": 162000,
  "milestones": [
    {"name": "Discovery complete", "due": "2025-04-30", "status": "completed"},
    {"name": "Dev sprint 1", "due": "2025-06-30", "status": "at_risk", "critical_path": true}
  ],
  "blockers": [
    {
      "description": "Client hasn't approved final designs",
      "raised_date": "2025-06-10",
      "resolved": false,
      "critical_path": true
    }
  ],
  "pm_notes": "Client is becoming harder to reach.",
  "last_updated": "2025-07-01"
}
```

Valid milestone statuses: `completed`, `in_progress`, `at_risk`, `not_started`, `overdue`.

---

## Weekly Report Schema

Reports are saved to `data/weekly_outputs/{project_id}_{YYYY-MM-DD}.json`:

```json
{
  "project_id": "",
  "project_name": "",
  "report_date": "",
  "rag_status": "GREEN | AMBER | RED",
  "overall_score": 0.0,
  "dimension_scores": {
    "schedule": 0.0,
    "budget": 0.0,
    "milestones": 0.0,
    "blockers": 0.0,
    "sentiment": 0.0
  },
  "executive_summary": "",
  "flags": [],
  "data_gaps": [],
  "recommended_action": ""
}
```

---

## Design Decisions

### Provider-agnostic LLM abstraction

All LLM calls are routed through a single `LLMClient` class (`agent/llm_client.py`). Provider SDKs (`openai`, `anthropic`) are imported lazily inside their respective methods — never at the module level. This means:

- You can switch providers with a single environment variable change, with zero code modifications.
- The agent will still import and run (for non-LLM tasks) even if you don't have every SDK installed.
- Groq and Ollama are handled via the OpenAI-compatible SDK — just different `base_url` and `api_key` values.

### JSON project format

Projects are stored as plain JSON files rather than a database for maximum portability. The format is intentionally flat and human-editable so that PMs can update data without technical tooling. The agent validates and handles missing fields gracefully.

### Messy data handling

Missing or incomplete fields are treated as **Amber-risk signals**, not errors:

- Every missing field that affects scoring is recorded in `data_gaps` in the report output.
- Conservative defaults are applied (e.g., missing PM notes → sentiment score 0.5).
- The executive summary explicitly calls out what data was assumed and why.
- The agent **never crashes** on missing data — it degrades gracefully and explains its assumptions.

### Deterministic filenames

Weekly output filenames follow `{project_id}_{YYYY-MM-DD}.json`. Re-running the agent on the same date overwrites the existing file, making reruns idempotent. The monthly synthesis always reads the latest file per project per day.

---

## File Structure

```
project-health-agent/
├── README.md
├── rag_methodology.md        # Full RAG scoring framework documentation
├── requirements.txt
├── scheduler.log             # Created on first scheduler run
├── agent/
│   ├── __init__.py
│   ├── llm_client.py         # Provider-agnostic LLM wrapper
│   ├── main.py               # CLI entrypoint
│   ├── prompts.py            # Prompt templates
│   ├── rag_engine.py         # RAG scoring logic
│   ├── report_generator.py   # JSON report serialiser
│   └── scheduler.py          # APScheduler wrapper
├── synthesis/
│   ├── __init__.py
│   ├── monthly_synthesis.py  # Trend analysis + LLM synthesis
│   └── pptx_generator.py     # python-pptx presentation builder
├── data/
│   ├── sample_projects/
│   │   ├── project_alpha.json  # Amber — blocked, budget overrun
│   │   ├── project_beta.json   # Green — on track
│   │   └── project_gamma.json  # Red — critical blockers, major overrun
│   └── weekly_outputs/         # Auto-populated by the agent
└── outputs/
    └── monthly_presentation.pptx  # Auto-generated
```
