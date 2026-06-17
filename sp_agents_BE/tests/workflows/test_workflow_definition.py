"""Unit tests for workflow definition validation."""
import pytest

from lib.workflow_definition import (
    DEFAULT_WORKFLOW_DEFINITION,
    topo_sort_sub_agent_nodes,
    validate_workflow_definition,
)


def _linear_definition() -> dict:
    return {
        "viewport": {"x": 0, "y": 0, "zoom": 1},
        "nodes": [
            {"id": "input-1", "type": "input", "label": "Start", "position": {"x": 0, "y": 0}},
            {
                "id": "node-a",
                "type": "sub_agent",
                "sub_agent_id": "canva",
                "role": "Draft",
                "position": {"x": 200, "y": 0},
            },
            {
                "id": "node-b",
                "type": "sub_agent",
                "sub_agent_id": "microsoft",
                "role": "Publish",
                "position": {"x": 400, "y": 0},
            },
        ],
        "edges": [
            {"id": "e1", "source": "input-1", "target": "node-a"},
            {"id": "e2", "source": "node-a", "target": "node-b"},
        ],
    }


def test_default_definition_allows_create_without_sub_agents() -> None:
    validate_workflow_definition(DEFAULT_WORKFLOW_DEFINITION, require_sub_agents=False)


def test_validate_requires_single_input_node() -> None:
    definition = _linear_definition()
    definition["nodes"].append(
        {"id": "input-2", "type": "input", "label": "Extra", "position": {"x": 0, "y": 100}}
    )
    with pytest.raises(ValueError, match="exactly one input"):
        validate_workflow_definition(definition)


def test_validate_rejects_cycle() -> None:
    definition = _linear_definition()
    definition["edges"].append({"id": "e3", "source": "node-b", "target": "node-a"})
    with pytest.raises(ValueError, match="cycle"):
        validate_workflow_definition(definition)


def test_topo_sort_returns_sub_agents_in_order() -> None:
    nodes, _parents, _by_id, input_id = topo_sort_sub_agent_nodes(_linear_definition())
    assert input_id == "input-1"
    assert [n["id"] for n in nodes] == ["node-a", "node-b"]
