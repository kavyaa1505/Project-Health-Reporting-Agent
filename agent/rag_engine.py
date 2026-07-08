"""
RAG Engine — computes per-dimension health scores and derives an overall RAG status.

All LLM calls are routed through LLMClient.  No provider SDK is imported here.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from agent.llm_client import LLMClient
from agent.prompts import (
    REASONING_SYSTEM,
    REASONING_USER,
    SENTIMENT_SYSTEM,
    SENTIMENT_USER,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# RAG thresholds
# ---------------------------------------------------------------------------
GREEN_THRESHOLD = 0.40
RED_THRESHOLD = 0.70

WEIGHTS = {
    "schedule": 0.30,
    "budget": 0.25,
    "milestones": 0.20,
    "blockers": 0.15,
    "sentiment": 0.10,
}


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass
class RAGResult:
    """Full output from the RAG engine for a single project."""

    project_id: str
    project_name: str
    status: str  # GREEN | AMBER | RED
    score: float  # composite 0.0–1.0
    dimension_scores: dict[str, float] = field(default_factory=dict)
    reasoning: str = ""
    flags: list[str] = field(default_factory=list)
    data_gaps: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class RAGEngine:
    """
    Computes a RAG health assessment for a project dict.

    Usage:
        engine = RAGEngine(project_data, llm_client)
        result = engine.evaluate()
    """

    def __init__(self, project: dict[str, Any], llm_client: LLMClient) -> None:
        self.project = project
        self.llm = llm_client
        self.data_gaps: list[str] = []
        self.flags: list[str] = []

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def evaluate(self) -> RAGResult:
        """Run the full RAG assessment and return a RAGResult."""
        dim = {}
        dim["schedule"] = self._score_schedule()
        dim["budget"] = self._score_budget()
        dim["milestones"] = self._score_milestones()
        dim["blockers"] = self._score_blockers()
        dim["sentiment"] = self._score_sentiment()

        composite = sum(dim[k] * WEIGHTS[k] for k in dim)
        composite = min(1.0, max(0.0, composite))

        status = self._derive_status(composite, dim)

        reasoning = self._generate_reasoning(status, composite, dim)

        return RAGResult(
            project_id=self.project.get("project_id", "unknown"),
            project_name=self.project.get("project_name", "Unknown Project"),
            status=status,
            score=round(composite, 4),
            dimension_scores={k: round(v, 4) for k, v in dim.items()},
            reasoning=reasoning,
            flags=self.flags,
            data_gaps=self.data_gaps,
        )

    # ------------------------------------------------------------------
    # Dimension scorers
    # ------------------------------------------------------------------

    def _score_schedule(self) -> float:
        """Score schedule slippage as a proportion of milestones slipped or at-risk."""
        milestones = self.project.get("milestones")
        if not milestones:
            self.data_gaps.append("milestones field missing — defaulting schedule score to 0.5")
            logger.warning("Project '%s': milestones missing", self.project.get("project_id"))
            return 0.5

        today = date.today()
        total = len(milestones)
        if total == 0:
            return 0.0

        slipped_weight = 0.0
        for ms in milestones:
            status = ms.get("status", "")
            due_str = ms.get("due", "")
            due = _parse_date(due_str)

            if status == "completed":
                continue  # completed milestones don't penalise

            if status in ("overdue",) or (due and due < today and status != "completed"):
                slipped_weight += 1.0
                if ms.get("critical_path"):
                    self.flags.append(f"Critical-path milestone overdue: {ms.get('name')}")
            elif status == "at_risk":
                slipped_weight += 0.5

        score = min(1.0, slipped_weight / total)
        if score >= RED_THRESHOLD:
            self.flags.append("Schedule: multiple milestones overdue or at risk")
        return score

    def _score_budget(self) -> float:
        """Score budget variance: abs(actual - planned) / planned."""
        planned = self.project.get("budget_planned")
        actual = self.project.get("budget_actual")

        if planned is None:
            self.data_gaps.append("budget_planned missing — skipping budget score (defaulting 0.5)")
            logger.warning("Project '%s': budget_planned missing", self.project.get("project_id"))
            return 0.5

        if actual is None:
            self.data_gaps.append("budget_actual missing — assuming 10% over-plan (score 0.5)")
            logger.warning("Project '%s': budget_actual missing", self.project.get("project_id"))
            return 0.5

        if planned == 0:
            self.data_gaps.append("budget_planned is zero — cannot compute variance (defaulting 0.5)")
            return 0.5

        variance = abs(actual - planned) / planned
        score = min(1.0, variance)

        if actual > planned:
            self.flags.append(
                f"Budget overrun: {actual - planned:,.0f} ({variance * 100:.1f}% over plan)"
            )
        elif actual < planned * 0.85:
            self.flags.append(
                "Significant under-spend: possible scope reduction or delayed work"
            )
        return score

    def _score_milestones(self) -> float:
        """Score milestone completion rate for milestones whose due date has passed."""
        milestones = self.project.get("milestones")
        if not milestones:
            # already logged in schedule scorer; don't double-log
            return 0.5

        today = date.today()
        due_now = [
            ms for ms in milestones
            if _parse_date(ms.get("due", "")) and _parse_date(ms.get("due", "")) <= today
        ]

        if not due_now:
            return 0.0  # nothing due yet — healthy

        completed = sum(1 for ms in due_now if ms.get("status") == "completed")
        stalled = [
            ms for ms in due_now
            if ms.get("status") == "not_started"
        ]

        if stalled:
            for ms in stalled:
                self.flags.append(f"Stalled milestone (no progress): {ms.get('name')}")

        rate = completed / len(due_now)
        score = 1 - rate

        if stalled and score < GREEN_THRESHOLD:
            score = GREEN_THRESHOLD  # Amber floor for stalled milestones

        return min(1.0, score)

    def _score_blockers(self) -> float:
        """Score blockers by count and age."""
        blockers = self.project.get("blockers", [])
        if not blockers:
            return 0.0

        today = date.today()
        open_blockers = [b for b in blockers if not b.get("resolved", False)]

        if not open_blockers:
            return 0.0

        weighted_sum = 0.0
        for blocker in open_blockers:
            raised = _parse_date(blocker.get("raised_date", ""))
            if raised:
                age_days = (today - raised).days
            else:
                age_days = 0
                self.data_gaps.append(
                    f"Blocker '{blocker.get('description', '')[:40]}' has no raised_date"
                )

            if blocker.get("critical_path"):
                self.flags.append(
                    f"Critical-path blocker: {blocker.get('description', '')[:60]}"
                )
                weight = 2.5
            elif age_days > 14:
                weight = 2.0
                self.flags.append(
                    f"Long-standing blocker ({age_days}d): {blocker.get('description', '')[:60]}"
                )
            elif age_days > 7:
                weight = 1.5
                self.flags.append(
                    f"Blocker unresolved >7 days ({age_days}d): "
                    f"{blocker.get('description', '')[:60]}"
                )
            else:
                weight = 1.0

            weighted_sum += weight

        # Normalise: assume >3 weighted units = Red
        score = min(1.0, weighted_sum / 3.0)
        return score

    def _score_sentiment(self) -> float:
        """LLM-score PM notes; fall back to 0.5 on any failure."""
        pm_notes = self.project.get("pm_notes", "").strip()
        if not pm_notes:
            self.data_gaps.append("pm_notes missing — sentiment defaulting to 0.5 (Amber-risk)")
            logger.warning("Project '%s': pm_notes missing", self.project.get("project_id"))
            return 0.5

        try:
            user_msg = SENTIMENT_USER.format(pm_notes=pm_notes)
            raw = self.llm.chat(system=SENTIMENT_SYSTEM, user=user_msg)
            parsed = _parse_json_response(raw)
            score = float(parsed.get("sentiment_score", 0.5))
            score = max(0.0, min(1.0, score))
            sentiment_flags = parsed.get("flags", [])
            self.flags.extend(sentiment_flags)
            return score
        except Exception as exc:
            logger.warning(
                "Project '%s': sentiment scoring failed (%s) — defaulting to 0.5",
                self.project.get("project_id"),
                exc,
            )
            self.data_gaps.append(f"Sentiment LLM call failed ({exc}) — defaulted to 0.5")
            return 0.5

    # ------------------------------------------------------------------
    # Status derivation
    # ------------------------------------------------------------------

    def _derive_status(self, composite: float, dim: dict[str, float]) -> str:
        """
        Derive RAG status from composite score with floor rules.

        Rules:
        - composite >= RED_THRESHOLD → RED (unless overridden upward by floors)
        - composite >= GREEN_THRESHOLD → AMBER
        - composite < GREEN_THRESHOLD → GREEN, unless floors apply

        Floor rules:
        - Any single dimension >= RED_THRESHOLD → minimum AMBER
        - Critical-path blocker or critical-path overdue milestone → minimum RED
        - >= 2 dimensions >= GREEN_THRESHOLD → minimum AMBER
        """
        critical_flags = [
            f for f in self.flags
            if "critical" in f.lower() or "critical-path" in f.lower()
        ]

        # Raw threshold
        if composite >= RED_THRESHOLD:
            return "RED"

        # Critical-path blocker or milestone → RED floor
        if critical_flags:
            return "RED"

        if composite >= GREEN_THRESHOLD:
            return "AMBER"

        # Green candidate — check floors
        amber_dims = sum(1 for v in dim.values() if v >= GREEN_THRESHOLD)
        if amber_dims >= 2:
            return "AMBER"

        any_red_dim = any(v >= RED_THRESHOLD for v in dim.values())
        if any_red_dim:
            return "AMBER"

        return "GREEN"

    # ------------------------------------------------------------------
    # Reasoning
    # ------------------------------------------------------------------

    def _generate_reasoning(
        self, status: str, composite: float, dim: dict[str, float]
    ) -> str:
        """Call the LLM to produce a plain-English executive summary."""
        try:
            user_msg = REASONING_USER.format(
                project_name=self.project.get("project_name", "Unknown"),
                project_id=self.project.get("project_id", "unknown"),
                rag_status=status,
                overall_score=composite,
                schedule_score=dim.get("schedule", 0.0),
                budget_score=dim.get("budget", 0.0),
                milestone_score=dim.get("milestones", 0.0),
                blocker_score=dim.get("blockers", 0.0),
                sentiment_score=dim.get("sentiment", 0.0),
                flags=", ".join(self.flags) if self.flags else "None",
                data_gaps=", ".join(self.data_gaps) if self.data_gaps else "None",
                raw_project_data=json.dumps(self.project, indent=2, default=str),
            )
            return self.llm.chat(system=REASONING_SYSTEM, user=user_msg)
        except Exception as exc:
            logger.warning(
                "Project '%s': reasoning LLM call failed (%s)",
                self.project.get("project_id"),
                exc,
            )
            return (
                f"[Automated summary unavailable — LLM call failed: {exc}] "
                f"RAG status: {status}. Composite score: {composite:.2f}. "
                f"Top flags: {'; '.join(self.flags[:3]) if self.flags else 'None'}."
            )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_date(date_str: str) -> date | None:
    """Parse an ISO date string (YYYY-MM-DD) and return a date object, or None."""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_json_response(raw: str) -> dict:
    """
    Extract and parse a JSON object from an LLM response string.
    Handles cases where the model accidentally adds prose or code fences.
    """
    # Strip markdown code fences if present
    cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()

    # Try to find a JSON object
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        return json.loads(match.group())

    raise ValueError(f"No JSON object found in LLM response: {raw[:200]!r}")
