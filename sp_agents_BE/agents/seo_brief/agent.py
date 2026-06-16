"""
SEO Brief Agent — LangGraph implementation.
Input:  SEOBriefRequest (keyword_cluster, geo, competitors, client_id)
Output: SEOBrief — validated Pydantic model, Asana task created.
"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from agents.seo_brief.schema import SEOBrief, SEOBriefRequest
from agents.seo_brief.tools import TOOLS

if TYPE_CHECKING:
    from lib.runner import AgentRunner

AGENT_NAME = "seo_brief_agent"

SYSTEM_PROMPT = """You are an expert SEO content strategist for a digital marketing agency.

Your job is to produce a structured SEO content brief given:
- A keyword cluster (primary + supporting keywords)
- A target geography / market
- Competitor domains to benchmark against

## Steps
1. Call get_keyword_overview for all provided keywords to get volume, difficulty, and CPC.
2. Call get_related_keywords on the top primary keyword to expand the cluster.
3. Select the best primary keyword based on volume-to-difficulty ratio.
4. Draft the brief: title, meta description, H1, H2 headings, internal link suggestions,
   recommended word count, and a 3–5 sentence outline.
5. Call create_asana_task — name = article title, notes = full brief summary.
6. Return ONLY a single valid JSON object. No prose before or after it.

## Output schema
{
  "title": "string",
  "meta_description": "string (120–160 chars)",
  "target_keyword": "string",
  "cluster_keywords": ["string"],
  "h1": "string",
  "h2_headings": ["string"],
  "internal_link_suggestions": ["string"],
  "word_count_target": integer,
  "brief_outline": "string (3–5 sentences)",
  "confidence_score": float (0.0–1.0),
  "asana_task_id": "string"
}

## Rules
- JSON only. No markdown fences. No explanation text outside the JSON object.
- confidence_score: 1.0 = strong keyword data, 0.5 = thin data, 0.0 = no data.
- word_count_target: based on niche depth and competitor content length estimates.
"""

_runner: AgentRunner | None = None


def _get_runner() -> AgentRunner:
    from lib.runner import AgentRunner

    global _runner
    if _runner is None:
        _runner = AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=TOOLS,
        )
    return _runner


async def run(request: SEOBriefRequest) -> SEOBrief:
    user_message = (
        f"Keyword cluster: {json.dumps(request.keyword_cluster)}\n"
        f"Target geography: {request.geo}\n"
        f"Competitor domains: {json.dumps(request.competitors)}"
    )
    result = await _get_runner().run(user_message, request.client_id)
    return SEOBrief(**result)


async def stream(request: SEOBriefRequest) -> AsyncIterator[dict]:
    user_message = (
        f"Keyword cluster: {json.dumps(request.keyword_cluster)}\n"
        f"Target geography: {request.geo}\n"
        f"Competitor domains: {json.dumps(request.competitors)}"
    )
    async for event in _get_runner().stream(user_message, request.client_id):
        yield event
