from unittest.mock import MagicMock, patch

import pytest

import agents.seo_brief.tools as tools_module
from agents.seo_brief.tools import (
    create_asana_task,
    get_keyword_overview,
    get_related_keywords,
)


def _mock_response(text: str) -> MagicMock:
    mock = MagicMock()
    mock.text = text
    mock.raise_for_status = MagicMock()
    return mock


class TestGetKeywordOverview:
    def test_mock_returns_keywords_without_http(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_MOCK", True)
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "")
        with patch("agents.seo_brief.tools.requests.get") as mock_get:
            result = get_keyword_overview.invoke(
                {"keywords": ["foo bar"], "database": "us"}
            )
        mock_get.assert_not_called()
        assert result["_mock"] is True
        assert result["keywords"][0]["keyword"] == "foo bar"
        assert "volume" in result["keywords"][0]

    def test_parses_semrush_response(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_MOCK", False)
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "test_key")
        mock_resp = _mock_response(
            "Keyword;Volume;KD;CPC\npersonal injury lawyer;1000;45;12.50"
        )
        with patch("agents.seo_brief.tools.requests.get", return_value=mock_resp) as mock_get:
            result = get_keyword_overview.invoke(
                {"keywords": ["personal injury lawyer"], "database": "us"}
            )
        assert result["keywords"][0] == {
            "keyword": "personal injury lawyer",
            "volume": 1000,
            "difficulty": 45,
            "cpc": 12.5,
        }
        call_params = mock_get.call_args.kwargs["params"]
        assert call_params["key"] == "test_key"
        assert call_params["database"] == "us"

    def test_empty_data_rows_returns_empty_list(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_MOCK", False)
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "test_key")
        mock_resp = _mock_response("Keyword;Volume;KD;CPC")
        with patch("agents.seo_brief.tools.requests.get", return_value=mock_resp):
            result = get_keyword_overview.invoke(
                {"keywords": ["kw"], "database": "us"}
            )
        assert result["keywords"] == []

    def test_raises_when_api_key_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_MOCK", False)
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "")
        with pytest.raises(EnvironmentError, match="SEMRUSH_API_KEY"):
            get_keyword_overview.invoke({"keywords": ["test"], "database": "us"})


class TestGetRelatedKeywords:
    def test_mock_returns_related_without_http(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_MOCK", True)
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "")
        with patch("agents.seo_brief.tools.requests.get") as mock_get:
            result = get_related_keywords.invoke(
                {"seed_keyword": "seed", "database": "us", "limit": 5}
            )
        mock_get.assert_not_called()
        assert result["_mock"] is True
        assert len(result["related_keywords"]) == 5

    def test_parses_related_keywords(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_MOCK", False)
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "test_key")
        mock_resp = _mock_response("Keyword;Volume;KD\ninjury attorney;500;40")
        with patch("agents.seo_brief.tools.requests.get", return_value=mock_resp):
            result = get_related_keywords.invoke(
                {"seed_keyword": "injury lawyer", "database": "us", "limit": 20}
            )
        assert result["related_keywords"][0] == {
            "keyword": "injury attorney",
            "volume": 500,
            "difficulty": 40,
        }

    def test_raises_when_api_key_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "SEMRUSH_API_MOCK", False)
        monkeypatch.setattr(tools_module, "SEMRUSH_API_KEY", "")
        with pytest.raises(EnvironmentError, match="SEMRUSH_API_KEY"):
            get_related_keywords.invoke(
                {"seed_keyword": "kw", "database": "us", "limit": 5}
            )


class TestCreateAsanaTask:
    def test_returns_task_gid(self, monkeypatch):
        monkeypatch.setattr(tools_module, "ASANA_ACCESS_TOKEN", "token")
        monkeypatch.setattr(tools_module, "ASANA_PROJECT_GID", "proj123")
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": {"gid": "987654321"}}
        mock_resp.raise_for_status = MagicMock()
        with patch("agents.seo_brief.tools.requests.post", return_value=mock_resp) as mock_post:
            result = create_asana_task.invoke(
                {"name": "Test Task", "notes": "Notes here"}
            )
        assert result["task_gid"] == "987654321"
        call_kwargs = mock_post.call_args.kwargs
        assert call_kwargs["headers"]["Authorization"] == "Bearer token"
        assert "proj123" in call_kwargs["json"]["data"]["projects"]

    def test_raises_when_token_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "ASANA_ACCESS_TOKEN", "")
        with pytest.raises(EnvironmentError, match="ASANA_ACCESS_TOKEN"):
            create_asana_task.invoke({"name": "Task", "notes": "Notes"})

    def test_raises_when_project_gid_missing(self, monkeypatch):
        monkeypatch.setattr(tools_module, "ASANA_ACCESS_TOKEN", "token")
        monkeypatch.setattr(tools_module, "ASANA_PROJECT_GID", "")
        with pytest.raises(EnvironmentError, match="ASANA_PROJECT_GID"):
            create_asana_task.invoke({"name": "Task", "notes": "Notes"})
