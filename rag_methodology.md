# RAG Methodology — Project Health Reporting Agent

## Overview

This document defines the Red-Amber-Green (RAG) scoring framework used by the Project Health Reporting Agent to assess project status across five dimensions. Each dimension produces a normalised score (0.0–1.0, where higher = worse health) and is combined into a composite score that determines the overall RAG status.

---

## Dimension Definitions

### 1. Schedule Slippage (Weight: 30%)

Measures the proportion of milestones that are overdue or at risk relative to all milestones.

| Status | Threshold |
|---|---|
| 🟢 Green | < 10% of milestones slipped or at risk |
| 🟡 Amber | 10–30% slipped or at risk |
| 🔴 Red | > 30% slipped, or any critical-path milestone is overdue |

**Score formula**: `(overdue + at_risk) / total_milestones`

A milestone counts as "slipped" if its `due` date is in the past and status is not `completed`. "At risk" milestones with future due dates contribute half-weight (0.5 each).

---

### 2. Budget Burn (Weight: 25%)

Measures variance between actual spend and planned budget.

| Status | Threshold |
|---|---|
| 🟢 Green | Actual spend within ±5% of planned |
| 🟡 Amber | 5–15% over or under plan |
| 🔴 Red | > 15% variance, or forecast indicates end-of-project overrun |

**Score formula**: `abs(actual - planned) / planned`, capped at 1.0. Under-spend is treated as a risk signal (possible scope reduction or delayed work) and contributes equally.

---

### 3. Milestone Health (Weight: 20%)

Tracks completion rate and stall detection within the reporting period.

| Status | Threshold |
|---|---|
| 🟢 Green | ≥ 80% of due milestones completed on time |
| 🟡 Amber | 50–79% completed, or any milestone stalled (no status update in the period) |
| 🔴 Red | < 50% completed, or multiple stalled milestones |

**Score formula**: `1 - (completed / total_due)`. Stalled milestones (status `not_started` past their due date) trigger an automatic Amber floor.

---

### 4. Blockers (Weight: 15%)

Evaluates open blockers by count and age.

| Status | Threshold |
|---|---|
| 🟢 Green | No open blockers, or all blockers < 3 days old |
| 🟡 Amber | Any open blocker unresolved for > 7 days (automatic Amber floor) |
| 🔴 Red | Any open blocker on the critical path, or blocker > 14 days unresolved |

**Score formula**: `min(1.0, open_blockers * age_weight)` where `age_weight = 1.0` for blockers < 7 days, `1.5` for 7–14 days, `2.0` for > 14 days.

---

### 5. Stakeholder Sentiment (Weight: 10%)

Derived from free-text PM notes via LLM scoring. The LLM returns a numeric score and a list of flags (e.g., "escalation language", "client dissatisfaction").

| Status | Threshold |
|---|---|
| 🟢 Green | Score < 0.35 — neutral or positive language |
| 🟡 Amber | Score 0.35–0.65 — mild concern, hedging, or vague risks |
| 🔴 Red | Score > 0.65 — negative keywords, explicit blockers, escalation language |

Sentiment score pushes the composite status up one level if strong negative language is detected (e.g., a Green project with very negative notes becomes Amber).

---

## Composite Scoring

The overall RAG score is a weighted average of the five dimension scores:

```
composite = (schedule * 0.30) + (budget * 0.25) + (milestones * 0.20)
          + (blockers * 0.15) + (sentiment * 0.10)
```

**Thresholds**:
- 🟢 **Green**: composite < 0.40
- 🟡 **Amber**: 0.40 ≤ composite < 0.70
- 🔴 **Red**: composite ≥ 0.70

Any dimension in Red state applies a floor: the composite cannot produce a Green output. Any dimension in Amber state prevents a Green output if two or more dimensions are Amber simultaneously.

---

## Data Gap Handling

Missing fields are treated as **Amber-risk signals**, not failures:

| Missing Field | Conservative Default | Gap Logged |
|---|---|---|
| `budget_actual` | Assume 10% over-plan (score 0.5) | Yes |
| `milestones` | Assume 50% health (score 0.5) | Yes |
| `blockers` | Assume no blockers (score 0.0) | No |
| `pm_notes` | Sentiment defaults to 0.5 (Amber) | Yes |
| `last_updated` > 14 days | Stale data warning, Amber floor | Yes |

All gaps are recorded in the `data_gaps` field of the report output and surfaced explicitly in the executive summary. The agent will never crash on missing data; instead it explains what it assumed and why.

---

## Assumptions & Limitations

1. Sentiment scoring accuracy depends on LLM quality; scores should be treated as indicative, not definitive.
2. The composite weighting is configurable and should be reviewed quarterly against actual project outcomes.
3. This framework assumes milestone due dates and budget figures are updated at least weekly; stale data degrades signal quality.
4. Critical-path designation is not inferred automatically — it must be flagged in the project data (`"critical_path": true`).
