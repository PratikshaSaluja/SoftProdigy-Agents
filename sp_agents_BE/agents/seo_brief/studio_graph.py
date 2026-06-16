"""
Compiled graph for LangGraph Studio only (`langgraph dev`).
Loads eagerly — set ANTHROPIC_API_KEY in `.env` for local studio.
Runtime API uses lazy init in agent.py so Cloud Run can bind :8080 without failing import.
"""
from agents.seo_brief.agent import AGENT_NAME, SYSTEM_PROMPT, TOOLS
from lib.runner import AgentRunner

graph = AgentRunner(
    agent_name=AGENT_NAME,
    system_prompt=SYSTEM_PROMPT,
    tools=TOOLS,
).graph
