"""
Report Generator — serialises RAGResult to JSON and saves to data/weekly_outputs/.

Filenames are deterministic: {project_id}_{YYYY-MM-DD}.json
Re-running on the same date overwrites the existing file.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import date
from pathlib import Path
from typing import Any

from agent.rag_engine import RAGResult

logger = logging.getLogger(__name__)

# Default output directory relative to the project root
DEFAULT_OUTPUT_DIR = Path(__file__).parent.parent / "data" / "weekly_outputs"


class ReportGenerator:
    """
    Produces and persists a weekly health report from a RAGResult.

    Args:
        output_dir: Directory where JSON reports are saved.
                    Defaults to data/weekly_outputs/ relative to the repo root.
    """

    def __init__(self, output_dir: Path | str | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(
        self, result: RAGResult, project_data: dict[str, Any], report_date: date | None = None
    ) -> dict[str, Any]:
        """
        Build the weekly report dict, save it to disk, and return it.

        Args:
            result:       The RAGResult produced by RAGEngine.
            project_data: The original raw project dict (for context).
            report_date:  Date to stamp the report (defaults to today).

        Returns:
            The report dict as saved.
        """
        if report_date is None:
            report_date = date.today()

        report = self._build_report(result, project_data, report_date)
        self._save(report, result.project_id, report_date)
        return report

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_report(
        self,
        result: RAGResult,
        project_data: dict[str, Any],
        report_date: date,
    ) -> dict[str, Any]:
        """Construct the report dict from the RAGResult."""
        # Extract a short recommended action from the reasoning (last sentence)
        recommended_action = _extract_recommended_action(result.reasoning)

        return {
            "project_id": result.project_id,
            "project_name": result.project_name,
            "report_date": report_date.isoformat(),
            "rag_status": result.status,
            "overall_score": result.score,
            "dimension_scores": result.dimension_scores,
            "executive_summary": result.reasoning,
            "flags": result.flags,
            "data_gaps": result.data_gaps,
            "recommended_action": recommended_action,
            # Snapshot key project metadata for auditability
            "_meta": {
                "budget_planned": project_data.get("budget_planned"),
                "budget_actual": project_data.get("budget_actual"),
                "milestone_count": len(project_data.get("milestones", [])),
                "open_blocker_count": sum(
                    1 for b in project_data.get("blockers", [])
                    if not b.get("resolved", False)
                ),
                "last_updated": project_data.get("last_updated"),
            },
        }

    def _save(self, report: dict[str, Any], project_id: str, report_date: date) -> None:
        """Write the report JSON to disk, overwriting any existing file for that date."""
        filename = f"{project_id}_{report_date.isoformat()}.json"
        filepath = self.output_dir / filename

        with open(filepath, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, default=str)

        logger.info("Report saved: %s", filepath)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_recommended_action(reasoning: str) -> str:
    """
    Heuristically extract the last sentence from the reasoning text as the
    recommended action.  Falls back to a generic message if reasoning is empty.
    """
    if not reasoning:
        return "Review project data and engage project sponsor."

    # Split on sentence-ending punctuation
    sentences = [s.strip() for s in reasoning.replace("\n", " ").split(".") if s.strip()]
    if sentences:
        # The last meaningful sentence is typically the recommendation
        return sentences[-1].rstrip(".") + "."
    return reasoning[:200]
