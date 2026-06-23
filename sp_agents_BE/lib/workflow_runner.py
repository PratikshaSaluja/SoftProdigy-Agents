"""Deterministic workflow execution — sub-agent nodes in topological order."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from lib.sub_agent_invoker import SubAgentInvoker
from lib.workflow_definition import topo_sort_sub_agent_nodes


class WorkflowRunner:
    def __init__(
        self,
        *,
        workflow_name: str,
        definition: dict[str, Any],
        invoker: SubAgentInvoker,
        sub_agent_model_config: dict[str, dict],
    ) -> None:
        self.workflow_name = workflow_name
        self._definition = definition
        self._invoker = invoker
        self._sub_agent_model_config = sub_agent_model_config

    async def stream(
        self,
        user_input: str,
        *,
        target_node_id: str | None = None,
        should_stop: Callable[[], Awaitable[bool]] | None = None,
    ) -> AsyncIterator[dict]:
        sub_agent_nodes, parents, node_by_id, input_id = topo_sort_sub_agent_nodes(self._definition)
        node_outputs: dict[str, str] = {input_id: user_input}
        steps: list[dict[str, Any]] = []
        scope = "node" if target_node_id else "workflow"

        if target_node_id:
            node = node_by_id.get(target_node_id)
            if not node or node.get("type") != "sub_agent":
                yield {
                    "type": "error",
                    "message": f"Node '{target_node_id}' not found or is not a sub-agent node",
                }
                return
            nodes_to_run = [node]
        else:
            nodes_to_run = sub_agent_nodes

        for node in nodes_to_run:
            node_id = str(node["id"])
            sub_agent_id = str(node["sub_agent_id"])

            if should_stop and await should_stop():
                yield {
                    "type": "cancelled",
                    "node_id": node_id,
                    "sub_agent_id": sub_agent_id,
                    "scope": scope,
                    "message": "Execution stopped by user",
                }
                return

            role = str(node.get("role") or "").strip()
            if target_node_id:
                current_input = user_input
            else:
                upstream = parents.get(node_id) or [input_id]
                parts = [node_outputs.get(pid, "") for pid in upstream]
                current_input = "\n\n---\n\n".join(p for p in parts if p) or user_input
            task = f"{role}\n\n---\nInput:\n{current_input}" if role else current_input

            yield {
                "type": "node_start",
                "node_id": node_id,
                "sub_agent_id": sub_agent_id,
            }

            try:
                output = await self._invoker.invoke(
                    sub_agent_id,
                    task=task,
                    history=None,
                    model_config=self._sub_agent_model_config.get(sub_agent_id) or {},
                )
            except asyncio.CancelledError:
                yield {
                    "type": "cancelled",
                    "node_id": node_id,
                    "sub_agent_id": sub_agent_id,
                    "scope": scope,
                    "message": "Execution stopped by user",
                }
                return
            except Exception as exc:
                yield {
                    "type": "node_error",
                    "node_id": node_id,
                    "sub_agent_id": sub_agent_id,
                    "message": str(exc),
                }
                yield {"type": "error", "message": str(exc)}
                return

            node_outputs[node_id] = output
            step = {
                "node_id": node_id,
                "sub_agent_id": sub_agent_id,
                "output": output,
            }
            steps.append(step)
            yield {
                "type": "node_complete",
                "node_id": node_id,
                "sub_agent_id": sub_agent_id,
                "output": output,
            }

        if target_node_id and nodes_to_run:
            final_output = node_outputs.get(nodes_to_run[-1]["id"], user_input)
        else:
            final_output = node_outputs.get(sub_agent_nodes[-1]["id"], user_input) if sub_agent_nodes else user_input
        yield {
            "type": "done",
            "output": final_output,
            "steps": steps,
        }
