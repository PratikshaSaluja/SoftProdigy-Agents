"""Tests for Canva Connect REST tools."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from agents.canva.tools import (
    _build_autofill_data_from_brief,
    _infer_template_query,
    make_tools,
    normalize_canva_access_token,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("abc123", "abc123"),
        ("Bearer tok", "tok"),
        ("bearer tok", "tok"),
        ('"quoted"', "quoted"),
        ("'quoted'", "quoted"),
        ("  Bearer  spaced  ", "spaced"),
    ],
)
def test_normalize_canva_access_token(raw: str, expected: str) -> None:
    assert normalize_canva_access_token(raw) == expected


def test_infer_template_query_birthday() -> None:
    assert _infer_template_query("happy birthday vivek with greeting", "") == "birthday"


def test_build_autofill_data_maps_headline_and_body() -> None:
    dataset = {
        "hero_headline": {"type": "text"},
        "greeting_message": {"type": "text"},
        "logo_image": {"type": "image"},
    }
    data = _build_autofill_data_from_brief(
        dataset,
        brief="Happy birthday Vivek! Wishing you a playful year ahead.",
        title="Happy Birthday Vivek",
    )
    assert data["hero_headline"]["text"] == "Happy Birthday Vivek"
    assert "Vivek" in data["greeting_message"]["text"]
    assert "logo_image" not in data


@pytest.mark.asyncio
async def test_create_design_from_brief_autofills_template() -> None:
    tools = make_tools("token")
    t = _tool_by_name(tools, "create_design_from_brief")

    list_payload = {"items": [{"id": "BT1", "title": "Birthday Card"}]}
    dataset_payload = {"dataset": {"headline": {"type": "text"}, "message": {"type": "text"}}}
    post_autofill = {"job": {"id": "job-1"}}
    job_success = {
        "job": {
            "id": "job-1",
            "status": "success",
            "result": {
                "design": {
                    "id": "DA999",
                    "title": "Happy Birthday Vivek",
                    "urls": {"edit_url": "https://canva.com/edit/DA999"},
                }
            },
        }
    }

    client = AsyncMock()
    client.get = AsyncMock(
        side_effect=[
            MagicMock(
                raise_for_status=MagicMock(),
                json=MagicMock(return_value=list_payload),
            ),
            MagicMock(
                raise_for_status=MagicMock(),
                json=MagicMock(return_value=dataset_payload),
            ),
            MagicMock(
                raise_for_status=MagicMock(),
                json=MagicMock(return_value=job_success),
            ),
        ]
    )
    client.post = AsyncMock(
        return_value=MagicMock(
            raise_for_status=MagicMock(),
            json=MagicMock(return_value=post_autofill),
        )
    )
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=None)

    with patch("agents.canva.tools.httpx.AsyncClient", return_value=cm), patch(
        "agents.canva.tools.asyncio.sleep", new_callable=AsyncMock
    ):
        out = await t.ainvoke(
            {
                "brief": 'create design showing "happy birthday vivek" and a playful greeting',
                "title": "Happy Birthday Vivek",
            }
        )

    assert "Design created from brand template" in out
    assert "DA999" in out
    assert "headline" in out
    autofill_body = client.post.await_args.kwargs["json"]
    assert autofill_body["data"]["headline"]["text"] == "Happy Birthday Vivek"


def _fake_client(*, get_payload=None, post_payload=None, get_side_effect=None):
    client = AsyncMock()
    get_resp = MagicMock()
    get_resp.raise_for_status = MagicMock()
    get_resp.json = MagicMock(return_value=get_payload or {})
    post_resp = MagicMock()
    post_resp.raise_for_status = MagicMock()
    post_resp.json = MagicMock(return_value=post_payload or {})
    if get_side_effect is not None:
        client.get = AsyncMock(side_effect=get_side_effect)
    else:
        client.get = AsyncMock(return_value=get_resp)
    client.post = AsyncMock(return_value=post_resp)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=None)
    return cm, client


def _tool_by_name(tools, name: str):
    for t in tools:
        if t.name == name:
            return t
    raise AssertionError(f"tool {name} not found")


@pytest.mark.asyncio
async def test_create_design_preset() -> None:
    tools = make_tools("token")
    t = _tool_by_name(tools, "create_design")
    payload = {
        "design": {
            "id": "DA123",
            "title": "Q3 Campaign",
            "urls": {"edit_url": "https://canva.com/edit/DA123"},
        }
    }
    cm, client = _fake_client(post_payload=payload)
    with patch("agents.canva.tools.httpx.AsyncClient", return_value=cm):
        out = await t.ainvoke({"title": "Q3 Campaign", "design_type": "presentation"})

    assert "Design created successfully" in out
    assert "DA123" in out
    assert "https://canva.com/edit/DA123" in out
    body = client.post.await_args.kwargs["json"]
    assert body["design_type"] == {"type": "preset", "name": "presentation"}


@pytest.mark.asyncio
async def test_list_designs_returns_lines() -> None:
    tools = make_tools("token")
    t = _tool_by_name(tools, "list_designs")
    payload = {
        "items": [
            {
                "id": "DA1",
                "title": "Holiday",
                "urls": {"edit_url": "https://canva.com/edit/DA1"},
            }
        ]
    }
    cm, _client = _fake_client(get_payload=payload)
    with patch("agents.canva.tools.httpx.AsyncClient", return_value=cm):
        out = await t.ainvoke({"query": "holiday"})

    assert "Holiday" in out
    assert "DA1" in out


@pytest.mark.asyncio
async def test_create_design_handles_401() -> None:
    tools = make_tools("token")
    t = _tool_by_name(tools, "create_design")

    async def _raise_401(*_args, **_kwargs):
        req = httpx.Request("POST", "https://api.canva.com/rest/v1/designs")
        resp = httpx.Response(401, request=req)
        raise httpx.HTTPStatusError("unauthorized", request=req, response=resp)

    client = AsyncMock()
    client.post = AsyncMock(side_effect=_raise_401)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=None)

    with patch("agents.canva.tools.httpx.AsyncClient", return_value=cm):
        out = await t.ainvoke({"title": "Test"})

    assert "401" in out
    assert "CANVA_ACCESS_TOKEN" in out


@pytest.mark.asyncio
async def test_export_design_polls_until_success() -> None:
    tools = make_tools("token")
    t = _tool_by_name(tools, "export_design")

    post_resp = MagicMock()
    post_resp.raise_for_status = MagicMock()
    post_resp.json = MagicMock(return_value={"job": {"id": "job-1", "status": "in_progress"}})

    in_progress = MagicMock()
    in_progress.raise_for_status = MagicMock()
    in_progress.json = MagicMock(return_value={"job": {"id": "job-1", "status": "in_progress"}})

    success = MagicMock()
    success.raise_for_status = MagicMock()
    success.json = MagicMock(
        return_value={
            "job": {
                "id": "job-1",
                "status": "success",
                "urls": ["https://export.canva.com/file.pdf"],
            }
        }
    )

    client = AsyncMock()
    client.post = AsyncMock(return_value=post_resp)
    client.get = AsyncMock(side_effect=[in_progress, success])
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=None)

    with patch("agents.canva.tools.httpx.AsyncClient", return_value=cm), patch(
        "agents.canva.tools.asyncio.sleep", new_callable=AsyncMock
    ):
        out = await t.ainvoke({"design_id": "DA123", "format_type": "pdf"})

    assert "Export ready" in out
    assert "https://export.canva.com/file.pdf" in out
