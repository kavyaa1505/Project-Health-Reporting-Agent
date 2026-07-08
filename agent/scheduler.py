"""
APScheduler wrapper — runs --all every Monday at 08:00.

Run as a background process:
    Windows PowerShell:
        Start-Process python -ArgumentList "-m agent.scheduler" -WindowStyle Hidden
    Linux/macOS:
        nohup python -m agent.scheduler &

Logs are written to scheduler.log in the project root.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).parent.parent / "scheduler.log"

# Configure file handler for the scheduler log
_file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
_file_handler.setFormatter(
    logging.Formatter("%(asctime)s  %(levelname)-8s  %(name)s  %(message)s")
)
logging.getLogger().addHandler(_file_handler)
logging.getLogger().setLevel(logging.INFO)

logger = logging.getLogger(__name__)


def _run_all_job() -> None:
    """Job function executed by APScheduler — evaluates all projects."""
    logger.info("Scheduler triggered: running --all at %s", datetime.now().isoformat())
    try:
        from agent.llm_client import LLMClient
        from agent.main import run_all
        from agent.report_generator import ReportGenerator

        llm = LLMClient()
        generator = ReportGenerator()
        results = run_all(llm, generator)
        statuses = {r.project_id: r.status for r in results}
        logger.info("Scheduled run complete. Statuses: %s", statuses)
    except Exception as exc:
        logger.error("Scheduled run failed: %s", exc, exc_info=True)


def start() -> None:
    """
    Configure and start the APScheduler blocking scheduler.
    Runs _run_all_job every Monday at 08:00 local time.
    """
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError as exc:
        logger.error("APScheduler not installed: %s", exc)
        sys.exit(1)

    scheduler = BlockingScheduler(timezone="local")
    scheduler.add_job(
        func=_run_all_job,
        trigger=CronTrigger(day_of_week="mon", hour=8, minute=0),
        id="weekly_health_report",
        name="Weekly Project Health Report",
        replace_existing=True,
    )

    logger.info(
        "Scheduler started. Next run: every Monday at 08:00. Log: %s", LOG_FILE
    )
    print(f"[Scheduler] Running. Logs → {LOG_FILE}. Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped by user.")
        print("\n[Scheduler] Stopped.")


if __name__ == "__main__":
    start()
