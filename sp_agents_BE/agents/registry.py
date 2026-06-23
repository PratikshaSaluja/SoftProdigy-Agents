"""Registry of agent implementations.

Each `agent_id` maps to code (tools + prompts). LLM provider/model come from Firestore `agents/{id}.config`.

GHL/Semrush MCP runners are imported only when those agents are selected so ``api.main`` (and Cloud Run
startup) does not eagerly load LangGraph/MCP stacks on every cold start.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AgentInfo:
    """Deprecated: kept for tooling/docs; list API reads from Firestore."""

    id: str
    name: str
    description: str


def get_orchestrator_runner(
    *,
    orchestrator_name: str,
    system_prompt: str,
    sub_agent_ids: list[str],
    sub_agent_model_config: dict[str, dict],
    google_access_token: str | None = None,
    microsoft_access_token: str | None = None,
    asana_access_token: str | None = None,
    ghl_private_integration_token: str | None = None,
    ghl_location_id: str | None = None,
    semrush_api_key: str | None = None,
    canva_access_token: str | None = None,
    canva_brand_kit_id: str | None = None,
    user_id: str | None = None,
    model_config: dict | None = None,
) -> Any:
    from lib.orchestrator_runner import OrchestratorRunner
    from lib.sub_agent_invoker import SubAgentInvoker

    invoker = SubAgentInvoker(
        google_access_token=google_access_token,
        microsoft_access_token=microsoft_access_token,
        asana_access_token=asana_access_token,
        ghl_private_integration_token=ghl_private_integration_token,
        ghl_location_id=ghl_location_id,
        semrush_api_key=semrush_api_key,
        canva_access_token=canva_access_token,
        canva_brand_kit_id=canva_brand_kit_id,
        user_id=user_id,
    )
    return OrchestratorRunner(
        orchestrator_name=orchestrator_name,
        system_prompt=system_prompt,
        sub_agent_ids=sub_agent_ids,
        sub_agent_model_config=sub_agent_model_config,
        invoker=invoker,
        model_config=model_config,
    )


def get_runner(
    agent_id: str,
    google_access_token: str | None = None,
    microsoft_access_token: str | None = None,
    asana_access_token: str | None = None,
    ghl_private_integration_token: str | None = None,
    ghl_location_id: str | None = None,
    semrush_api_key: str | None = None,
    canva_access_token: str | None = None,
    canva_brand_kit_id: str | None = None,
    user_id: str | None = None,
    model_config: dict | None = None,
) -> Any:
    """Return an AgentRunner for the given agent_id, or None if unknown or missing auth."""
    if agent_id == "seo_brief":
        from lib.runner import AgentRunner
        from agents.seo_brief.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.seo_brief.tools import TOOLS

        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=TOOLS,
            model_config=model_config,
        )

    if agent_id == "sheets":
        from lib.runner import AgentRunner
        from agents.sheets.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.sheets.tools import make_tools

        if not google_access_token:
            return None  # caller will return 400
        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=make_tools(google_access_token),
            model_config=model_config,
        )

    if agent_id == "google_docs":
        from lib.runner import AgentRunner
        from agents.google_docs.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.google_docs.tools import make_tools

        if not google_access_token:
            return None  # caller will return 400
        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=make_tools(google_access_token),
            model_config=model_config,
        )

    if agent_id == "microsoft":
        from lib.runner import AgentRunner
        from agents.microsoft.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.microsoft.tools import make_tools

        if not microsoft_access_token:
            return None
        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=make_tools(microsoft_access_token),
            model_config=model_config,
        )

    if agent_id == "asana":
        from lib.runner import AgentRunner
        from agents.asana.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.asana.tools import make_tools

        if not asana_access_token:
            return None
        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=make_tools(asana_access_token),
            model_config=model_config,
        )

    if agent_id == "client_agent":
        from lib.runner import AgentRunner
        from agents.client_agent.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.client_agent.tools import make_tools

        if not user_id:
            return None
        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=make_tools(user_id, model_config=model_config),
            model_config=model_config,
        )

    if agent_id == "ghl":
        from agents.ghl.mcp_tools import normalize_ghl_pit
        from agents.ghl.runner import GHLMCPAgentRunner

        pit = normalize_ghl_pit(ghl_private_integration_token or "")
        if not pit:
            return None
        lid = (ghl_location_id or "").strip() or None
        return GHLMCPAgentRunner(
            pit=pit,
            location_id=lid,
            model_config=model_config,
        )

    if agent_id == "semrush":
        from agents.semrush.mcp_tools import normalize_semrush_api_key
        from agents.semrush.runner import SemrushMCPAgentRunner

        key = normalize_semrush_api_key(semrush_api_key or "")
        if not key:
            return None
        return SemrushMCPAgentRunner(api_key=key, model_config=model_config)

    if agent_id == "canva":
        from lib.runner import AgentRunner
        from agents.canva.agent import AGENT_NAME, SYSTEM_PROMPT
        from agents.canva.tools import make_tools, normalize_canva_access_token

        token = normalize_canva_access_token(canva_access_token or "")
        if not token:
            return None
        bid = (canva_brand_kit_id or "").strip() or None
        return AgentRunner(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            tools=make_tools(token, default_brand_kit_id=bid),
            model_config=model_config,
        )

    return None
