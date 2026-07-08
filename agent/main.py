"""
CLI entrypoint for the Project Health Reporting Agent.

Usage:
    python -m agent.main --project data/sample_projects/project_alpha.json
    python -m agent.main --all
    python -m agent.main --all --schedule weekly
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

# ---------------------------------------------------------------------------
# Logging setup — must happen before any local imports that use logger
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

from agent.llm_client import LLMClient
from agent.rag_engine import RAGEngine, RAGResult
from agent.report_generator import ReportGenerator

# Force UTF-8 stdout so Rich can render on Windows without cp1252 errors
_utf8_stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
console = Console(file=_utf8_stdout, highlight=False)

# Colour map for RAG status
RAG_STYLE = {
    "GREEN": "bold green",
    "AMBER": "bold yellow",
    "RED": "bold red",
}
# ASCII-safe badges (no ● which breaks Windows cp1252)
RAG_BADGE = {
    "GREEN": "[bold green][GREEN][/bold green]",
    "AMBER": "[bold yellow][AMBER][/bold yellow]",
    "RED": "[bold red][ RED ][/bold red]",
}

SAMPLE_DIR = Path(__file__).parent.parent / "data" / "sample_projects"


# ---------------------------------------------------------------------------
# Core run functions
# ---------------------------------------------------------------------------


def run_project(project_path: Path, llm: LLMClient, generator: ReportGenerator) -> RAGResult:
    """Load, evaluate, and report on a single project file."""
    with open(project_path, encoding="utf-8") as fh:
        project_data = json.load(fh)

    engine = RAGEngine(project_data, llm)
    result = engine.evaluate()
    generator.generate(result, project_data)

    _print_project_result(result)
    return result


def run_all(llm: LLMClient, generator: ReportGenerator) -> list[RAGResult]:
    """Evaluate all projects in data/sample_projects/."""
    project_files = sorted(SAMPLE_DIR.glob("*.json"))
    if not project_files:
        console.print("[yellow]No project files found in data/sample_projects/[/yellow]")
        return []

    results: list[RAGResult] = []
    for pf in project_files:
        console.rule(f"[dim]Processing {pf.name}[/dim]")
        result = run_project(pf, llm, generator)
        results.append(result)

    _print_portfolio_summary(results)
    return results


# ---------------------------------------------------------------------------
# Rich output helpers
# ---------------------------------------------------------------------------


def _print_project_result(result: RAGResult) -> None:
    """Print a rich-formatted block for a single project result."""
    badge = RAG_BADGE.get(result.status, result.status)
    style = RAG_STYLE.get(result.status, "white")

    # Header panel
    console.print(
        Panel(
            f"{badge}  [bold]{result.project_name}[/bold]  (ID: {result.project_id})\n"
            f"Composite Score: [bold]{result.score:.3f}[/bold]",
            title="[bold blue]Project Health Report[/bold blue]",
            border_style=style.split()[-1],  # green | yellow | red
            padding=(0, 2),
        )
    )

    # Dimension scores table
    table = Table(box=box.SIMPLE_HEAD, show_header=True, header_style="bold cyan")
    table.add_column("Dimension", style="dim")
    table.add_column("Score", justify="right")
    table.add_column("Status", justify="center")

    for dim, score in result.dimension_scores.items():
        if score < 0.40:
            dim_status = "[green]GREEN[/green]"
        elif score < 0.70:
            dim_status = "[yellow]AMBER[/yellow]"
        else:
            dim_status = "[red]RED[/red]"
        table.add_row(dim.capitalize(), f"{score:.3f}", dim_status)

    console.print(table)

    # Executive summary
    if result.reasoning:
        console.print(
            Panel(
                result.reasoning,
                title="[bold]Executive Summary[/bold]",
                border_style="blue",
                padding=(0, 2),
            )
        )

    # Flags
    if result.flags:
        console.print("[bold yellow]Flags:[/bold yellow]")
        for flag in result.flags:
            console.print(f"  [yellow]>>[/yellow] {flag}")

    # Data gaps
    if result.data_gaps:
        console.print("[bold magenta]Data Gaps:[/bold magenta]")
        for gap in result.data_gaps:
            console.print(f"  [magenta]~~[/magenta] {gap}")

    console.print()


def _print_portfolio_summary(results: list[RAGResult]) -> None:
    """Print a portfolio-level RAG summary table."""
    console.rule("[bold blue]Portfolio Summary[/bold blue]")
    table = Table(box=box.ROUNDED, show_header=True, header_style="bold white on navy_blue")
    table.add_column("Project", style="bold")
    table.add_column("Status", justify="center")
    table.add_column("Score", justify="right")
    table.add_column("Top Flag", style="dim")

    for r in results:
        badge = RAG_BADGE.get(r.status, r.status)
        top_flag = r.flags[0][:50] if r.flags else "-"
        table.add_row(r.project_name, badge, f"{r.score:.3f}", top_flag)

    console.print(table)


# ---------------------------------------------------------------------------
# Scheduler integration
# ---------------------------------------------------------------------------


def start_scheduler() -> None:
    """Start APScheduler to run --all every Monday at 08:00."""
    from agent.scheduler import start as scheduler_start
    scheduler_start()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="project-health-agent",
        description="Project Health Reporting Agent — RAG-based project assessment",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--project",
        metavar="PATH",
        help="Path to a single project JSON file",
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="Evaluate all projects in data/sample_projects/",
    )
    parser.add_argument(
        "--schedule",
        choices=["weekly"],
        default=None,
        help="Run on a schedule (weekly = every Monday 08:00). Keeps the process alive.",
    )
    parser.add_argument(
        "--output-dir",
        metavar="DIR",
        default=None,
        help="Override the weekly_outputs directory",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.schedule == "weekly":
        console.print("[bold cyan]Starting scheduler — will run every Monday at 08:00.[/bold cyan]")
        start_scheduler()
        return 0

    try:
        llm = LLMClient()
    except ValueError as exc:
        console.print(f"[bold red]Configuration error:[/bold red] {exc}")
        return 1

    generator = ReportGenerator(output_dir=args.output_dir)

    if args.project:
        project_path = Path(args.project)
        if not project_path.exists():
            console.print(f"[bold red]File not found:[/bold red] {project_path}")
            return 1
        run_project(project_path, llm, generator)
    elif args.all:
        run_all(llm, generator)

    return 0


if __name__ == "__main__":
    sys.exit(main())
