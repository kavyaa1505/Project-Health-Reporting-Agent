"""
Monthly Synthesis — reads all weekly output JSON files, computes trends per project,
and calls the LLM to produce cross-project strategic insights.

Usage:
    python -m synthesis.monthly_synthesis
    python -m synthesis.monthly_synthesis --month 2025-07
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

WEEKLY_OUTPUTS_DIR = Path(__file__).parent.parent / "data" / "weekly_outputs"
STATUS_RANK = {"GREEN": 0, "AMBER": 1, "RED": 2}
STATUS_SYMBOL = {"GREEN": "↑", "AMBER": "→", "RED": "↓"}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_weekly_reports(
    output_dir: Path, month: str | None = None
) -> dict[str, list[dict[str, Any]]]:
    """
    Load all weekly report JSON files from output_dir.

    Args:
        output_dir: Directory containing {project_id}_{YYYY-MM-DD}.json files.
        month:      Optional filter like "2025-07" to restrict to a specific month.

    Returns:
        Dict mapping project_id → list of report dicts, sorted by report_date ascending.
    """
    projects: dict[str, list[dict[str, Any]]] = defaultdict(list)
    files = sorted(output_dir.glob("*.json"))

    for filepath in files:
        try:
            with open(filepath, encoding="utf-8") as fh:
                report = json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Skipping %s: %s", filepath.name, exc)
            continue

        report_date = report.get("report_date", "")
        if month and not report_date.startswith(month):
            continue

        project_id = report.get("project_id", filepath.stem.rsplit("_", 1)[0])
        projects[project_id].append(report)

    # Sort each project's reports chronologically
    for pid in projects:
        projects[pid].sort(key=lambda r: r.get("report_date", ""))

    return dict(projects)


# ---------------------------------------------------------------------------
# Trend computation
# ---------------------------------------------------------------------------


def compute_trend(reports: list[dict[str, Any]]) -> str:
    """
    Compute trend direction for a project's list of sorted reports.

    Returns: "improving" | "degrading" | "stable"
    """
    if len(reports) < 2:
        return "stable"

    first_status = reports[0].get("rag_status", "AMBER")
    last_status = reports[-1].get("rag_status", "AMBER")

    first_rank = STATUS_RANK.get(first_status, 1)
    last_rank = STATUS_RANK.get(last_status, 1)

    if last_rank < first_rank:
        return "improving"
    elif last_rank > first_rank:
        return "degrading"
    else:
        # Compare numeric scores for nuance
        first_score = reports[0].get("overall_score", 0.5)
        last_score = reports[-1].get("overall_score", 0.5)
        if last_score < first_score - 0.05:
            return "improving"
        elif last_score > first_score + 0.05:
            return "degrading"
        return "stable"


def compute_project_summary(
    project_id: str, reports: list[dict[str, Any]]
) -> dict[str, Any]:
    """Build a per-project summary dict for consumption by the PPTX generator and LLM."""
    trend = compute_trend(reports)
    latest = reports[-1] if reports else {}

    all_flags: list[str] = []
    for r in reports:
        all_flags.extend(r.get("flags", []))
    unique_flags = list(dict.fromkeys(all_flags))  # preserve order, deduplicate

    return {
        "project_id": project_id,
        "project_name": latest.get("project_name", project_id),
        "current_status": latest.get("rag_status", "AMBER"),
        "current_score": latest.get("overall_score", 0.5),
        "trend": trend,
        "trend_symbol": {"improving": "↑", "degrading": "↓", "stable": "→"}[trend],
        "dimension_scores": latest.get("dimension_scores", {}),
        "all_flags": unique_flags[:10],  # top 10 distinct flags
        "data_gaps": latest.get("data_gaps", []),
        "executive_summary": latest.get("executive_summary", ""),
        "recommended_action": latest.get("recommended_action", ""),
        "report_dates": [r.get("report_date") for r in reports],
        "score_history": [r.get("overall_score") for r in reports],
    }


# ---------------------------------------------------------------------------
# LLM synthesis
# ---------------------------------------------------------------------------


def generate_synthesis(
    project_summaries: list[dict[str, Any]],
    period: str,
) -> str:
    """Call the LLM to produce 5 cross-project insight bullets."""
    from agent.llm_client import LLMClient
    from agent.prompts import SYNTHESIS_SYSTEM, SYNTHESIS_USER

    llm = LLMClient()

    summary_text = ""
    for ps in project_summaries:
        summary_text += (
            f"\nProject: {ps['project_name']} (ID: {ps['project_id']})\n"
            f"  Current Status: {ps['current_status']}  Score: {ps['current_score']:.2f}\n"
            f"  Trend: {ps['trend']} {ps['trend_symbol']}\n"
            f"  Top Flags: {', '.join(ps['all_flags'][:5]) or 'None'}\n"
            f"  Recommended Action: {ps['recommended_action'] or 'N/A'}\n"
        )

    user_msg = SYNTHESIS_USER.format(period=period, project_summaries=summary_text.strip())

    try:
        response = llm.chat(system=SYNTHESIS_SYSTEM, user=user_msg)
        return response
    except Exception as exc:
        logger.error("Synthesis LLM call failed: %s", exc)
        return (
            "• LLM synthesis unavailable — review individual project reports.\n"
            "• Check LLM_API_KEY and LLM_PROVIDER environment variables.\n"
            f"• Error: {exc}"
        )


# ---------------------------------------------------------------------------
# Main synthesis function
# ---------------------------------------------------------------------------


def run_synthesis(month: str | None = None, output_dir: Path | None = None) -> dict[str, Any]:
    """
    Full synthesis pipeline.

    Returns a synthesis dict consumed by pptx_generator.py.
    """
    directory = output_dir or WEEKLY_OUTPUTS_DIR
    if not directory.exists():
        logger.warning("weekly_outputs directory does not exist: %s", directory)
        return {}

    period = month or date.today().strftime("%B %Y")
    projects_data = load_weekly_reports(directory, month)

    if not projects_data:
        logger.warning("No weekly reports found for period: %s", period)
        return {}

    project_summaries = [
        compute_project_summary(pid, reports)
        for pid, reports in projects_data.items()
    ]

    logger.info("Generating LLM synthesis for %d projects...", len(project_summaries))
    insights_text = generate_synthesis(project_summaries, period)
    insight_bullets = _parse_bullets(insights_text)

    # Aggregate budget & milestone stats
    aggregate_stats = _compute_aggregate_stats(projects_data)

    synthesis = {
        "period": period,
        "report_date": date.today().isoformat(),
        "project_count": len(project_summaries),
        "project_summaries": project_summaries,
        "insight_bullets": insight_bullets,
        "aggregate_stats": aggregate_stats,
        "rag_distribution": _rag_distribution(project_summaries),
    }

    # Print summary to console
    _print_summary(synthesis)
    return synthesis


def _parse_bullets(text: str) -> list[str]:
    """Parse '•' separated bullets from LLM response."""
    bullets = [b.strip() for b in text.split("•") if b.strip()]
    # Also handle numbered or dash-prefixed lists
    if not bullets:
        bullets = [line.lstrip("0123456789.-) ").strip() for line in text.splitlines() if line.strip()]
    return bullets[:5]  # cap at 5


def _rag_distribution(summaries: list[dict]) -> dict[str, int]:
    dist = {"GREEN": 0, "AMBER": 0, "RED": 0}
    for s in summaries:
        status = s.get("current_status", "AMBER")
        dist[status] = dist.get(status, 0) + 1
    return dist


def _compute_aggregate_stats(projects_data: dict[str, list[dict]]) -> dict[str, Any]:
    """Compute portfolio-level aggregates."""
    total_planned = 0
    total_actual = 0
    total_milestones = 0
    completed_milestones = 0

    for reports in projects_data.values():
        latest = reports[-1] if reports else {}
        meta = latest.get("_meta", {})
        planned = meta.get("budget_planned") or 0
        actual = meta.get("budget_actual") or 0
        total_planned += planned
        total_actual += actual
        total_milestones += meta.get("milestone_count", 0)

    return {
        "total_budget_planned": total_planned,
        "total_budget_actual": total_actual,
        "budget_variance_pct": (
            round((total_actual - total_planned) / total_planned * 100, 1)
            if total_planned > 0 else None
        ),
        "total_milestones": total_milestones,
    }


def _print_summary(synthesis: dict[str, Any]) -> None:
    try:
        from rich.console import Console
        from rich.panel import Panel

        c = Console()
        dist = synthesis.get("rag_distribution", {})
        c.print(
            Panel(
                f"[bold]Period:[/bold] {synthesis['period']}\n"
                f"[bold]Projects:[/bold] {synthesis['project_count']}\n"
                f"[green]GREEN: {dist.get('GREEN', 0)}[/green]  "
                f"[yellow]AMBER: {dist.get('AMBER', 0)}[/yellow]  "
                f"[red]RED: {dist.get('RED', 0)}[/red]",
                title="[bold blue]Monthly Synthesis Complete[/bold blue]",
            )
        )
    except ImportError:
        print(f"Synthesis complete: {synthesis['project_count']} projects processed.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Monthly portfolio synthesis")
    parser.add_argument(
        "--month",
        default=None,
        metavar="YYYY-MM",
        help="Restrict to reports from this month (e.g. 2025-07)",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        metavar="DIR",
        help="Override the weekly_outputs directory",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    output_dir = Path(args.output_dir) if args.output_dir else None
    synthesis = run_synthesis(month=args.month, output_dir=output_dir)

    if not synthesis:
        print("No data available for synthesis.")
        return 1

    # Pass to PPTX generator
    from synthesis.pptx_generator import build_presentation

    build_presentation(synthesis)
    return 0


if __name__ == "__main__":
    sys.exit(main())
