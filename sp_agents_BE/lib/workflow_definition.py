"""Validation and graph utilities for workflow definitions."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


DEFAULT_WORKFLOW_DEFINITION: dict[str, Any] = {
    "viewport": {"x": 0, "y": 0, "zoom": 1},
    "nodes": [
        {
            "id": "input-1",
            "type": "input",
            "label": "Start",
            "position": {"x": 80, "y": 200},
        }
    ],
    "edges": [],
}


def _nodes(definition: dict[str, Any]) -> list[dict[str, Any]]:
    raw = definition.get("nodes")
    if not isinstance(raw, list):
        return []
    return [n for n in raw if isinstance(n, dict)]


def _edges(definition: dict[str, Any]) -> list[dict[str, Any]]:
    raw = definition.get("edges")
    if not isinstance(raw, list):
        return []
    return [e for e in raw if isinstance(e, dict)]


def validate_workflow_definition(
    definition: dict[str, Any],
    *,
    require_sub_agents: bool = True,
) -> None:
    nodes = _nodes(definition)
    edges = _edges(definition)

    input_nodes = [n for n in nodes if n.get("type") == "input"]
    sub_agent_nodes = [n for n in nodes if n.get("type") == "sub_agent"]

    if len(input_nodes) != 1:
        raise ValueError("Workflow must contain exactly one input node")
    if require_sub_agents and not sub_agent_nodes:
        raise ValueError("Workflow must contain at least one sub-agent node")

    node_ids = {str(n.get("id")) for n in nodes if n.get("id")}
    if len(node_ids) != len(nodes):
        raise ValueError("All workflow nodes must have unique ids")

    for node in sub_agent_nodes:
        sub_id = str(node.get("sub_agent_id") or "").strip()
        if not sub_id:
            raise ValueError(f"Sub-agent node '{node.get('id')}' is missing sub_agent_id")
        role = str(node.get("role") or "").strip()
        if require_sub_agents and not role:
            raise ValueError(f"Sub-agent node '{node.get('id')}' is missing role")

    adjacency: dict[str, list[str]] = defaultdict(list)
    in_degree: dict[str, int] = {nid: 0 for nid in node_ids}

    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source not in node_ids or target not in node_ids:
            raise ValueError("Edge references unknown node")
        adjacency[source].append(target)
        in_degree[target] = in_degree.get(target, 0) + 1

    input_id = str(input_nodes[0]["id"])
    reachable: set[str] = set()
    queue = deque([input_id])
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        for nxt in adjacency.get(current, []):
            if nxt not in reachable:
                queue.append(nxt)

    if require_sub_agents:
        for node in sub_agent_nodes:
            if str(node["id"]) not in reachable:
                raise ValueError(f"Sub-agent node '{node.get('id')}' is not reachable from input")

    # Kahn's algorithm for cycle detection + topo order over all reachable nodes
    local_in = {nid: in_degree.get(nid, 0) for nid in reachable}
    topo_queue = deque([nid for nid in reachable if local_in.get(nid, 0) == 0])
    visited = 0
    while topo_queue:
        current = topo_queue.popleft()
        visited += 1
        for nxt in adjacency.get(current, []):
            if nxt not in reachable:
                continue
            local_in[nxt] -= 1
            if local_in[nxt] == 0:
                topo_queue.append(nxt)
    if visited != len(reachable):
        raise ValueError("Workflow graph contains a cycle")


def topo_sort_sub_agent_nodes(
    definition: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, list[str]], dict[str, dict[str, Any]], str]:
    validate_workflow_definition(definition, require_sub_agents=True)
    nodes = _nodes(definition)
    edges = _edges(definition)
    node_by_id = {str(n["id"]): n for n in nodes}
    input_id = next(str(n["id"]) for n in nodes if n.get("type") == "input")

    adjacency: dict[str, list[str]] = defaultdict(list)
    in_degree: dict[str, int] = {str(n["id"]): 0 for n in nodes}
    for edge in edges:
        source = str(edge["source"])
        target = str(edge["target"])
        adjacency[source].append(target)
        in_degree[target] = in_degree.get(target, 0) + 1

    reachable: set[str] = set()
    queue = deque([input_id])
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        for nxt in adjacency.get(current, []):
            if nxt not in reachable:
                queue.append(nxt)

    local_in = {nid: in_degree.get(nid, 0) for nid in reachable}
    topo_queue = deque([nid for nid in reachable if local_in.get(nid, 0) == 0])
    order: list[str] = []
    while topo_queue:
        current = topo_queue.popleft()
        order.append(current)
        for nxt in adjacency.get(current, []):
            if nxt not in reachable:
                continue
            local_in[nxt] -= 1
            if local_in[nxt] == 0:
                topo_queue.append(nxt)

    parents: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        source = str(edge["source"])
        target = str(edge["target"])
        parents[target].append(source)

    sub_agent_order = [node_by_id[nid] for nid in order if node_by_id[nid].get("type") == "sub_agent"]
    return sub_agent_order, parents, node_by_id, input_id


def build_node_inputs(
    parents: dict[str, list[str]],
    node_outputs: dict[str, str],
    input_id: str,
    initial_input: str,
) -> dict[str, str]:
    """Resolve per-node input from upstream outputs."""
    resolved: dict[str, str] = {input_id: initial_input}

    def resolve(node_id: str) -> str:
        if node_id in resolved:
            return resolved[node_id]
        upstream = parents.get(node_id, [])
        if not upstream:
            return initial_input
        parts = [resolve(pid) for pid in upstream]
        value = "\n\n---\n\n".join(p for p in parts if p)
        resolved[node_id] = value
        return value

    for node_id in parents:
        resolve(node_id)
    return resolved
