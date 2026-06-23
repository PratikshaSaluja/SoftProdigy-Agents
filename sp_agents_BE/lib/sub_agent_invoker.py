"""Helper for executing a sub-agent and collecting its final output."""
from typing import Any

from agents.registry import get_runner


class SubAgentInvoker:
    def __init__(
        self,
        *,
        google_access_token: str | None,
        microsoft_access_token: str | None,
        asana_access_token: str | None,
        ghl_private_integration_token: str | None,
        ghl_location_id: str | None,
        semrush_api_key: str | None,
        canva_access_token: str | None,
        canva_brand_kit_id: str | None,
        user_id: str | None,
    ) -> None:
        self.google_access_token = google_access_token
        self.microsoft_access_token = microsoft_access_token
        self.asana_access_token = asana_access_token
        self.ghl_private_integration_token = ghl_private_integration_token
        self.ghl_location_id = ghl_location_id
        self.semrush_api_key = semrush_api_key
        self.canva_access_token = canva_access_token
        self.canva_brand_kit_id = canva_brand_kit_id
        self.user_id = user_id

    async def invoke(
        self,
        sub_agent_id: str,
        *,
        task: str,
        history: list[dict] | None,
        model_config: dict | None,
    ) -> str:
        runner = get_runner(
            sub_agent_id,
            google_access_token=self.google_access_token,
            microsoft_access_token=self.microsoft_access_token,
            asana_access_token=self.asana_access_token,
            ghl_private_integration_token=self.ghl_private_integration_token,
            ghl_location_id=self.ghl_location_id,
            semrush_api_key=self.semrush_api_key,
            canva_access_token=self.canva_access_token,
            canva_brand_kit_id=self.canva_brand_kit_id,
            user_id=self.user_id,
            model_config=model_config,
        )
        if runner is None:
            raise RuntimeError(f"Sub-agent '{sub_agent_id}' is unavailable or missing required auth")

        final_content: Any = None
        async for event in runner.stream(task, history=history):
            et = event.get("type")
            if et == "result":
                final_content = event.get("data")
            elif et == "error":
                raise RuntimeError(str(event.get("message") or "Sub-agent execution failed"))
        if final_content is None:
            return ""
        if isinstance(final_content, str):
            return final_content
        return str(final_content)
