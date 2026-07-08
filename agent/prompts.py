"""
Prompt templates for the Project Health Reporting Agent.

All prompts are plain strings.  They may contain {placeholder} tokens
that callers should format before passing to LLMClient.chat().
"""

# ---------------------------------------------------------------------------
# SENTIMENT_PROMPT
# ---------------------------------------------------------------------------
# Returns strictly-formatted JSON.  No markdown fences, no preamble.
# Expected response: {"sentiment_score": 0.0–1.0, "flags": [...]}

SENTIMENT_SYSTEM = (
    "You are a project health analyst specialising in stakeholder sentiment analysis. "
    "You read project manager notes and return a structured sentiment assessment. "
    "Respond ONLY with valid JSON — no markdown code fences, no explanation, no preamble. "
    "The JSON schema is exactly: "
    '{"sentiment_score": <float 0.0–1.0>, "flags": [<string>, ...]} '
    "where 0.0 = very positive, 1.0 = very negative/escalation language. "
    "Possible flag strings include: escalation_language, client_dissatisfaction, "
    "team_frustration, timeline_concern, budget_concern, resource_risk, "
    "executive_escalation, positive_momentum, stakeholder_satisfaction."
)

SENTIMENT_USER = (
    "Analyse the following project manager notes and return the sentiment JSON:\n\n"
    "PM Notes:\n{pm_notes}"
)

# ---------------------------------------------------------------------------
# REASONING_PROMPT
# ---------------------------------------------------------------------------
# Given dimension scores and raw project data, produce a plain-English
# 3–5 sentence executive summary.

REASONING_SYSTEM = (
    "You are a senior project management consultant preparing a concise executive briefing. "
    "Write in plain, professional English suitable for a C-suite audience. "
    "Be direct and specific — name the project, cite the specific issues, and give one "
    "concrete recommended action. Do not use bullet points or headings. "
    "Your response must be 3–5 sentences only."
)

REASONING_USER = """\
Project: {project_name} (ID: {project_id})
Overall RAG Status: {rag_status}
Composite Score: {overall_score:.2f}

Dimension Scores (0.0 = healthy, 1.0 = critical):
- Schedule Slippage: {schedule_score:.2f}
- Budget Burn:       {budget_score:.2f}
- Milestone Health:  {milestone_score:.2f}
- Blockers:          {blocker_score:.2f}
- Sentiment:         {sentiment_score:.2f}

Active Flags: {flags}
Data Gaps:    {data_gaps}

Raw Project Data:
{raw_project_data}

Provide a 3–5 sentence executive summary explaining: (1) the current RAG status, \
(2) the top two drivers of that status, and (3) one specific recommended action \
the project sponsor or steering committee should take this week.
"""

# ---------------------------------------------------------------------------
# SYNTHESIS_PROMPT
# ---------------------------------------------------------------------------
# Given a list of weekly RAG outputs across multiple projects, produce
# cross-project strategic insights for VP-level presentation.

SYNTHESIS_SYSTEM = (
    "You are a portfolio-level project management advisor preparing insights for a "
    "VP or C-suite audience. You analyse trends across multiple projects and identify "
    "systemic risks, patterns, and strategic recommendations. "
    "Return exactly 5 executive insight bullets, each starting with a strong action verb "
    "or clear assertion. Each bullet should be 1–2 sentences. "
    "Do not use headers, sub-bullets, or markdown formatting. "
    "Separate each bullet with a newline and a '•' character."
)

SYNTHESIS_USER = """\
Portfolio period: {period}

{project_summaries}

Write exactly 5 executive insight bullets (start each with •) covering:
cross-project trends, emerging risks, notable improvements or degradations, \
and the single most important action for leadership this month.
Keep each bullet to 1-2 sentences. No headers, no sub-bullets.
"""
