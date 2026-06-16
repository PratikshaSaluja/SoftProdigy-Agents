import pytest
from unittest.mock import MagicMock
from langchain_core.messages import AIMessage, HumanMessage

from lib.runner import AgentRunner


class TestParseJson:
    def test_plain_json(self):
        assert AgentRunner._parse_json('{"key": "value"}') == {"key": "value"}

    def test_json_with_backtick_json_fence(self):
        text = '```json\n{"key": "value"}\n```'
        assert AgentRunner._parse_json(text) == {"key": "value"}

    def test_json_with_plain_fence(self):
        text = '```\n{"key": "value"}\n```'
        assert AgentRunner._parse_json(text) == {"key": "value"}

    def test_whitespace_stripped(self):
        assert AgentRunner._parse_json('  {"key": 1}  ') == {"key": 1}

    def test_invalid_json_raises_value_error(self):
        with pytest.raises(ValueError, match="valid JSON"):
            AgentRunner._parse_json("not valid json")

    def test_prose_prefix_with_fenced_json(self):
        text = "Here is the result:\n```json\n{\"key\": \"value\"}\n```"
        assert AgentRunner._parse_json(text) == {"key": "value"}

    def test_fence_with_trailing_content_after_closing(self):
        text = "```json\n{\"key\": \"value\"}\n```\nSome trailing note."
        assert AgentRunner._parse_json(text) == {"key": "value"}


class TestExtractLastText:
    def test_string_content(self):
        messages = [HumanMessage(content="hi"), AIMessage(content="response")]
        assert AgentRunner._extract_last_text(messages) == "response"

    def test_list_content_extracts_text_blocks_only(self):
        messages = [
            AIMessage(content=[
                {"type": "text", "text": "hello"},
                {"type": "tool_use", "id": "x", "name": "some_tool"},
            ])
        ]
        assert AgentRunner._extract_last_text(messages) == "hello"

    def test_returns_last_ai_message_not_first(self):
        messages = [
            AIMessage(content="first"),
            HumanMessage(content="user turn"),
            AIMessage(content="last"),
        ]
        assert AgentRunner._extract_last_text(messages) == "last"

    def test_no_ai_message_returns_empty_string(self):
        assert AgentRunner._extract_last_text([HumanMessage(content="hi")]) == ""


class TestMakeConfig:
    def test_run_name(self):
        config = AgentRunner._make_config("seo_brief_agent", "client_abc")
        assert config["run_name"] == "seo_brief_agent"

    def test_tags_contain_agent_name_and_client(self):
        config = AgentRunner._make_config("seo_brief_agent", "client_abc")
        assert "seo_brief_agent" in config["tags"]
        assert "client:client_abc" in config["tags"]

    def test_metadata_fields(self):
        config = AgentRunner._make_config("seo_brief_agent", "client_abc")
        assert config["metadata"]["agent"] == "seo_brief_agent"
        assert config["metadata"]["client_id"] == "client_abc"


class TestToolLabel:
    def test_get_keyword_overview(self):
        assert AgentRunner._tool_label("get_keyword_overview") == "Fetching keyword data from SEMrush..."

    def test_get_related_keywords(self):
        assert AgentRunner._tool_label("get_related_keywords") == "Expanding keyword cluster..."

    def test_create_asana_task(self):
        assert AgentRunner._tool_label("create_asana_task") == "Creating Asana task..."

    def test_unknown_tool_falls_back(self):
        assert AgentRunner._tool_label("my_custom_tool") == "Running my_custom_tool..."


class TestAgentRunnerStream:
    # asyncio_mode = "auto" in pyproject.toml; no @pytest.mark.asyncio needed
    async def test_yields_step_event_on_tool_start(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, *, config, version):
            yield {"event": "on_tool_start", "name": "get_keyword_overview"}

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == [{"type": "step", "label": "Fetching keyword data from SEMrush..."}]

    async def test_yields_result_event_on_chain_end_with_valid_json(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, *, config, version):
            yield {
                "event": "on_chain_end",
                "data": {
                    "output": {
                        "messages": [AIMessage(content='{"title": "Test Title"}')]
                    }
                },
            }

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == [{"type": "result", "data": {"title": "Test Title"}}]

    async def test_emits_plain_text_fallback_when_no_json_result(self):
        """If the agent never produces valid JSON, the last non-empty text is emitted
        as a plain-text result so the user always gets a visible response."""
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, *, config, version):
            yield {
                "event": "on_chain_end",
                "data": {
                    "output": {
                        "messages": [AIMessage(content="Thinking about it...")]
                    }
                },
            }

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == [{"type": "result", "data": "Thinking about it..."}]

    async def test_no_event_when_chain_end_has_no_text_and_no_json(self):
        """A chain_end with empty text produces no events (not even a fallback)."""
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, *, config, version):
            yield {
                "event": "on_chain_end",
                "data": {"output": {"messages": [AIMessage(content="")]}},
            }

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == []

    async def test_yields_error_event_on_exception(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"

        async def fake_astream(input, *, config, version):
            raise RuntimeError("API timeout")
            yield  # pragma: no cover — makes this an async generator

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        events = [e async for e in runner.stream("hello")]
        assert events == [{"type": "error", "message": "API timeout"}]

    async def test_passes_client_id_in_config_tags(self):
        runner = object.__new__(AgentRunner)
        runner.agent_name = "test_agent"
        captured_config: dict = {}

        async def fake_astream(input, *, config, version):
            captured_config.update(config)
            return
            yield  # pragma: no cover

        runner.graph = MagicMock()
        runner.graph.astream_events = fake_astream

        async for _ in runner.stream("hello", client_id="client_xyz"):
            pass

        assert "client:client_xyz" in captured_config.get("tags", [])
