"""LangChain tools and session state for the Operations Brain agent."""
from dataclasses import dataclass, field

from langchain_core.tools import tool

from lib.client_models import MemoryWrite, ProposedAction
from lib.memory_service import MemoryService


@dataclass
class CaptureSession:
    """Mutable state shared between the pipeline and the agent's tools during a single capture run."""
    client_id: str
    memories_written: int = 0
    proposed_actions: list[ProposedAction] = field(default_factory=list)


def make_tools(session: CaptureSession, svc: MemoryService | None = None) -> list:
    """Return the three tools for the Operations Brain, bound to the given session."""
    if svc is None:
        svc = MemoryService()

    @tool
    async def search_memories(query: str, top_k: int = 5) -> str:
        """Search the client's memory for relevant context before writing new memories.

        Args:
            query: Natural language search query.
            top_k: Number of results to return (default 5).
        """
        results = await svc.search(session.client_id, query, top_k)
        if not results:
            return "No relevant memories found."
        lines = []
        for r in results:
            score = r.get("score", 0.0)
            lines.append(f"[{r['type']}] (score: {score:.2f}) {r['content']}")
        return "\n".join(lines)

    @tool
    async def write_memory(memory_type: str, content: str, tags: str = "") -> str:
        """Write a memory about the client.

        Args:
            memory_type: One of: insight, decision, problem, milestone, context.
            content: The full memory content to store.
            tags: Comma-separated tags (optional), e.g. "q2, ads, budget".
        """
        try:
            payload = MemoryWrite(
                client_id=session.client_id,
                type=memory_type,
                content=content,
                agent_id="operations_brain",
                tags=[t.strip() for t in tags.split(",") if t.strip()],
                source="agent_run",
            )
        except Exception as exc:
            return f"Invalid memory_type '{memory_type}'. Must be one of: insight, decision, problem, milestone, context. Error: {exc}"
        await svc.write(payload)
        session.memories_written += 1
        return f"Memory written: [{memory_type}] {content[:80]}{'...' if len(content) > 80 else ''}"

    @tool
    def propose_action(action_type: str, description: str, priority: str = "medium") -> str:
        """Propose a concrete next action for the account team.

        Args:
            action_type: One of: create_task, schedule_call, send_report, update_status, research, follow_up, other.
            description: Clear description of what needs to be done.
            priority: One of: low, medium, high (default medium).
        """
        try:
            action = ProposedAction(
                action_type=action_type,
                description=description,
                priority=priority,
            )
        except Exception as exc:
            return f"Invalid priority '{priority}'. Must be one of: low, medium, high. Error: {exc}"
        session.proposed_actions.append(action)
        return f"Action proposed: [{priority}] {action_type} — {description}"

    return [search_memories, write_memory, propose_action]
