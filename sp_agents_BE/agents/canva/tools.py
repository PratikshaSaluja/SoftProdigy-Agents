"""Canva Connect REST API tools for design creation and management."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import httpx
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

CANVA_API_BASE = "https://api.canva.com/rest/v1"
PRESET_DESIGN_TYPES = frozenset({"doc", "presentation", "email", "whiteboard"})
EXPORT_FORMATS = frozenset({"pdf", "png", "jpg", "gif", "pptx", "mp4", "csv"})
POLL_INTERVAL_SEC = 2.0
POLL_TIMEOUT_SEC = 60.0

_HEADLINE_FIELD_KEYS = ("headline", "title", "heading", "hero", "main", "name", "banner")
_BODY_FIELD_KEYS = ("body", "sub", "message", "greeting", "description", "caption", "text", "copy", "wish")
_TEMPLATE_QUERY_KEYWORDS = (
    "birthday",
    "greeting",
    "invitation",
    "poster",
    "card",
    "social",
    "instagram",
    "flyer",
    "celebration",
    "party",
    "announcement",
)


def normalize_canva_access_token(raw: str) -> str:
    """Strip accidental ``Bearer `` prefix from env or pasted header values."""
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    low = s.lower()
    if low.startswith("bearer "):
        return s[7:].strip()
    return s


def _canva_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def _canva_error_message(exc: httpx.HTTPStatusError, *, resource: str = "resource") -> str:
    status = exc.response.status_code
    try:
        body = exc.response.json()
        reason = body.get("message") or body.get("error", {}).get("message", "")
        if not reason and isinstance(body.get("code"), str):
            reason = body["code"]
    except Exception:
        reason = ""

    if status == 401:
        return (
            "ERROR 401 Unauthorized: The Canva access token is invalid or expired. "
            "Update CANVA_ACCESS_TOKEN on the API server with a fresh OAuth token."
        )
    if status == 403:
        return (
            f"ERROR 403 Forbidden: {reason}. "
            "Ensure the token has required scopes (design:content:read/write, brandtemplate:content:read)."
        )
    if status == 404:
        return f"ERROR 404 Not Found: The {resource} was not found. {reason}"
    return f"ERROR {status}: {reason or exc}"


def _format_design_summary(design: dict[str, Any]) -> str:
    design_id = design.get("id", "unknown")
    title = design.get("title", "Untitled")
    urls = design.get("urls") or {}
    edit_url = urls.get("edit_url") or design.get("url") or ""
    view_url = urls.get("view_url") or ""
    lines = [
        f"**{title}**",
        f"- Design ID: `{design_id}`",
    ]
    if edit_url:
        lines.append(f"- Edit URL: {edit_url}")
    if view_url:
        lines.append(f"- View URL: {view_url}")
    return "\n".join(lines)


async def _poll_job(
    client: httpx.AsyncClient,
    *,
    headers: dict[str, str],
    get_url: str,
    label: str,
) -> dict[str, Any]:
    deadline = time.monotonic() + POLL_TIMEOUT_SEC
    while time.monotonic() < deadline:
        resp = await client.get(get_url, headers=headers, timeout=30)
        resp.raise_for_status()
        job = resp.json().get("job") or {}
        status = job.get("status")
        if status == "success":
            return job
        if status == "failed":
            err = job.get("error") or {}
            code = err.get("code", "unknown")
            message = err.get("message", "Job failed")
            raise RuntimeError(f"{label} failed ({code}): {message}")
        await asyncio.sleep(POLL_INTERVAL_SEC)
    raise TimeoutError(f"{label} timed out after {int(POLL_TIMEOUT_SEC)}s")


def _infer_template_query(brief: str, template_query: str) -> str:
    explicit = (template_query or "").strip()
    if explicit:
        return explicit
    brief_lower = (brief or "").lower()
    for keyword in _TEMPLATE_QUERY_KEYWORDS:
        if keyword in brief_lower:
            return keyword
    words = [w for w in brief.split() if w.strip()]
    return " ".join(words[:4]) if words else "greeting"


def _build_autofill_data_from_brief(
    dataset: dict[str, Any],
    *,
    brief: str,
    title: str,
) -> dict[str, Any]:
    """Map brand-template text fields from a natural-language brief."""
    brief = (brief or "").strip()
    title = (title or "").strip()
    if not brief and not title:
        return {}

    primary = title or brief
    secondary = brief if title and title.lower() not in brief.lower() else ""

    text_fields = [
        name
        for name, field_def in dataset.items()
        if (field_def or {}).get("type") == "text"
    ]
    if not text_fields:
        return {}

    data: dict[str, Any] = {}
    headline_assigned = False
    body_assigned = False

    for name in text_fields:
        normalized = name.lower().replace("-", "_").replace(" ", "_")
        if not headline_assigned and any(key in normalized for key in _HEADLINE_FIELD_KEYS):
            data[name] = {"type": "text", "text": primary[:2000]}
            headline_assigned = True
        elif not body_assigned and any(key in normalized for key in _BODY_FIELD_KEYS):
            data[name] = {"type": "text", "text": (secondary or brief or primary)[:2000]}
            body_assigned = True

    for name in text_fields:
        if name in data:
            continue
        if not headline_assigned:
            data[name] = {"type": "text", "text": primary[:2000]}
            headline_assigned = True
        elif not body_assigned:
            data[name] = {"type": "text", "text": (secondary or brief or primary)[:2000]}
            body_assigned = True
        else:
            data[name] = {"type": "text", "text": brief[:2000]}

    return data


async def _list_brand_template_items(
    client: httpx.AsyncClient,
    *,
    headers: dict[str, str],
    query: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "limit": min(max(limit, 1), 50),
        "dataset": "non_empty",
    }
    q = (query or "").strip()
    if q:
        params["query"] = q
    resp = await client.get(
        f"{CANVA_API_BASE}/brand-templates",
        headers=headers,
        params=params,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("items") or []


async def _get_brand_template_dataset_map(
    client: httpx.AsyncClient,
    *,
    headers: dict[str, str],
    brand_template_id: str,
) -> dict[str, Any]:
    resp = await client.get(
        f"{CANVA_API_BASE}/brand-templates/{brand_template_id}/dataset",
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("dataset") or {}


async def _run_autofill_job(
    client: httpx.AsyncClient,
    *,
    headers: dict[str, str],
    brand_template_id: str,
    data: dict[str, Any],
    title: str,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "brand_template_id": brand_template_id,
        "data": data,
    }
    if title.strip():
        body["title"] = title.strip()
    resp = await client.post(
        f"{CANVA_API_BASE}/autofills",
        headers=headers,
        json=body,
        timeout=30,
    )
    resp.raise_for_status()
    job_id = (resp.json().get("job") or {}).get("id")
    if not job_id:
        raise RuntimeError("Autofill job started but no job id was returned.")
    job = await _poll_job(
        client,
        headers=headers,
        get_url=f"{CANVA_API_BASE}/autofills/{job_id}",
        label="Autofill job",
    )
    return job


async def _create_design_from_brand_template_copy(
    client: httpx.AsyncClient,
    *,
    headers: dict[str, str],
    brand_template_id: str,
    title: str,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": "brand_template",
        "brand_template_id": brand_template_id,
    }
    if title.strip():
        body["title"] = title.strip()
    resp = await client.post(
        f"{CANVA_API_BASE}/designs",
        headers=headers,
        json=body,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("design") or {}


def make_tools(
    canva_access_token: str,
    *,
    default_brand_kit_id: str | None = None,
) -> list:
    """Create Canva Connect API tools bound to the user's OAuth access token."""
    token = normalize_canva_access_token(canva_access_token)
    headers = _canva_headers(token)
    brand_kit_note = (default_brand_kit_id or "").strip()

    @tool
    async def create_design_from_brief(
        brief: str,
        title: str = "",
        template_query: str = "",
    ) -> str:
        """Create a design with visible text/content from the user's request (preferred for greetings, posters, cards).

        Searches brand templates, autofills text fields from `brief`, and returns an editable design.
        Use this instead of `create_design` when the user wants specific words, messages, or themed visuals.

        Args:
            brief: What the design should say/show, e.g. 'Happy birthday Vivek with a playful greeting'.
            title: Optional design title (defaults to a short summary of the brief).
            template_query: Optional search terms for picking a template (e.g. 'birthday', 'greeting').
        """
        text = (brief or "").strip()
        if not text:
            return "Provide a non-empty brief describing what the design should contain."

        design_title = (title or "").strip() or text[:80]
        search_query = _infer_template_query(text, template_query)

        try:
            async with httpx.AsyncClient() as client:
                templates = await _list_brand_template_items(
                    client, headers=headers, query=search_query, limit=10
                )
                if not templates and search_query:
                    templates = await _list_brand_template_items(
                        client, headers=headers, query="", limit=10
                    )

                if not templates:
                    return (
                        "No brand templates with autofill fields were found in your Canva account. "
                        "The Connect API cannot add text to a blank canvas — create or publish brand "
                        "templates in Canva (Brand Kit / templates with data fields), then try again."
                    )

                errors: list[str] = []
                for template in templates[:5]:
                    tid = str(template.get("id") or "").strip()
                    template_title = str(template.get("title") or "Template")
                    if not tid:
                        continue

                    try:
                        dataset = await _get_brand_template_dataset_map(
                            client, headers=headers, brand_template_id=tid
                        )
                    except httpx.HTTPStatusError as exc:
                        errors.append(f"{template_title}: {_canva_error_message(exc)}")
                        continue

                    autofill_data = _build_autofill_data_from_brief(
                        dataset, brief=text, title=design_title
                    )

                    if autofill_data:
                        try:
                            job = await _run_autofill_job(
                                client,
                                headers=headers,
                                brand_template_id=tid,
                                data=autofill_data,
                                title=design_title,
                            )
                            design = (job.get("result") or {}).get("design") or {}
                            if design:
                                filled = ", ".join(f"`{k}`" for k in autofill_data)
                                return (
                                    f"Design created from brand template **{template_title}** "
                                    f"(autofilled fields: {filled}).\n\n"
                                    f"{_format_design_summary(design)}"
                                )
                        except (httpx.HTTPStatusError, TimeoutError, RuntimeError) as exc:
                            msg = (
                                _canva_error_message(exc)
                                if isinstance(exc, httpx.HTTPStatusError)
                                else str(exc)
                            )
                            errors.append(f"{template_title} autofill: {msg}")
                            continue

                    try:
                        design = await _create_design_from_brand_template_copy(
                            client,
                            headers=headers,
                            brand_template_id=tid,
                            title=design_title,
                        )
                        if design:
                            return (
                                f"Design created from brand template **{template_title}**. "
                                "This template had no text autofill fields, so layout/background "
                                "come from the template — add or edit text in Canva using the edit link.\n\n"
                                f"{_format_design_summary(design)}"
                            )
                    except httpx.HTTPStatusError as exc:
                        errors.append(f"{template_title}: {_canva_error_message(exc)}")

        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="brand templates")

        detail = "\n".join(f"- {e}" for e in errors[:5])
        return (
            "Could not create a populated design from brand templates. "
            f"Tried query '{search_query}'."
            + (f"\n\nDetails:\n{detail}" if detail else "")
        )

    @tool
    async def create_design(
        title: str,
        design_type: str = "presentation",
        width: int | None = None,
        height: int | None = None,
    ) -> str:
        """Create a new **blank** Canva canvas (no text, images, or layout).

        Only use when the user explicitly wants an empty design to edit manually.
        For greetings, posters, birthday cards, or any specific message/visual, use
        `create_design_from_brief` instead.

        Args:
            title: Design title (required).
            design_type: Preset type — doc, presentation, email, or whiteboard. Ignored when width/height are set.
            width: Optional custom width in pixels (40–8000). Use with height for custom size.
            height: Optional custom height in pixels (40–8000).
        """
        t = (title or "").strip()
        if not t:
            return "Provide a non-empty title for the design."

        if width is not None and height is not None:
            body: dict[str, Any] = {
                "design_type": {"type": "custom", "width": width, "height": height},
                "title": t,
            }
        else:
            preset = (design_type or "presentation").strip().lower()
            if preset not in PRESET_DESIGN_TYPES:
                return (
                    f"Invalid design_type '{design_type}'. "
                    f"Use one of: {', '.join(sorted(PRESET_DESIGN_TYPES))}, or provide width and height."
                )
            body = {
                "design_type": {"type": "preset", "name": preset},
                "title": t,
            }

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{CANVA_API_BASE}/designs",
                    headers=headers,
                    json=body,
                    timeout=30,
                )
                resp.raise_for_status()
                design = resp.json().get("design") or {}
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="design")

        return (
            f"Design created successfully.\n\n{_format_design_summary(design)}\n\n"
            "Note: This is a blank canvas — open the edit URL to add text and visuals."
        )

    @tool
    async def create_design_from_brand_template(
        brand_template_id: str,
        title: str = "",
    ) -> str:
        """Create a new design as a copy of a brand template (preview API).

        Args:
            brand_template_id: Brand template ID from list_brand_templates.
            title: Optional title for the new design.
        """
        tid = (brand_template_id or "").strip()
        if not tid:
            return "Provide a brand_template_id."

        body: dict[str, Any] = {
            "type": "brand_template",
            "brand_template_id": tid,
        }
        if (title or "").strip():
            body["title"] = title.strip()

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{CANVA_API_BASE}/designs",
                    headers=headers,
                    json=body,
                    timeout=30,
                )
                resp.raise_for_status()
                design = resp.json().get("design") or {}
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="brand template")

        return f"Design created from brand template.\n\n{_format_design_summary(design)}"

    @tool
    async def list_designs(query: str = "", limit: int = 10) -> str:
        """List or search the user's Canva designs.

        Args:
            query: Optional search terms.
            limit: Max designs to return (default 10, max 50).
        """
        params: dict[str, Any] = {"limit": min(max(limit, 1), 50)}
        q = (query or "").strip()
        if q:
            params["query"] = q

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{CANVA_API_BASE}/designs",
                    headers=headers,
                    params=params,
                    timeout=30,
                )
                resp.raise_for_status()
                items = resp.json().get("items") or []
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="designs")

        if not items:
            return "No designs found." if not q else f"No designs found matching '{q}'."

        lines = []
        for item in items[: params["limit"]]:
            did = item.get("id", "?")
            title = item.get("title", "Untitled")
            edit_url = (item.get("urls") or {}).get("edit_url", "")
            line = f"- **{title}** (`{did}`)"
            if edit_url:
                line += f" — {edit_url}"
            lines.append(line)
        return "\n".join(lines)

    @tool
    async def get_design(design_id: str) -> str:
        """Get metadata and edit/view URLs for a Canva design by ID."""
        did = (design_id or "").strip()
        if not did:
            return "Provide a design_id."

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{CANVA_API_BASE}/designs/{did}",
                    headers=headers,
                    timeout=30,
                )
                resp.raise_for_status()
                design = resp.json().get("design") or {}
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="design")

        return _format_design_summary(design)

    @tool
    async def list_brand_templates(query: str = "", limit: int = 10) -> str:
        """List brand templates available for autofill or copying.

        Args:
            query: Optional search terms.
            limit: Max templates to return (default 10, max 50).
        """
        params: dict[str, Any] = {
            "limit": min(max(limit, 1), 50),
            "dataset": "non_empty",
        }
        q = (query or "").strip()
        if q:
            params["query"] = q

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{CANVA_API_BASE}/brand-templates",
                    headers=headers,
                    params=params,
                    timeout=30,
                )
                resp.raise_for_status()
                items = resp.json().get("items") or []
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="brand templates")

        if not items:
            return "No brand templates with autofill datasets found."

        lines = []
        if brand_kit_note:
            lines.append(f"(Default brand kit context: `{brand_kit_note}`)\n")
        for item in items[: params["limit"]]:
            tid = item.get("id", "?")
            title = item.get("title", "Untitled")
            create_url = item.get("create_url", "")
            line = f"- **{title}** — template_id: `{tid}`"
            if create_url:
                line += f" — {create_url}"
            lines.append(line)
        return "\n".join(lines)

    @tool
    async def get_brand_template_dataset(brand_template_id: str) -> str:
        """Get autofill field names and types for a brand template.

        Call this before autofill_brand_template to learn which fields to fill.
        """
        tid = (brand_template_id or "").strip()
        if not tid:
            return "Provide a brand_template_id."

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{CANVA_API_BASE}/brand-templates/{tid}/dataset",
                    headers=headers,
                    timeout=30,
                )
                resp.raise_for_status()
                dataset = resp.json().get("dataset") or {}
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="brand template dataset")

        if not dataset:
            return f"No autofill dataset fields found for template `{tid}`."

        lines = [f"Autofill fields for template `{tid}`:"]
        for field_name, field_def in dataset.items():
            ftype = (field_def or {}).get("type", "unknown")
            lines.append(f"- `{field_name}` ({ftype})")
        lines.append(
            "\nFor autofill_brand_template, pass data_fields_json with each field, e.g. "
            '{"headline": {"type": "text", "text": "Hello"}}'
        )
        return "\n".join(lines)

    @tool
    async def autofill_brand_template(
        brand_template_id: str,
        data_fields_json: str,
        title: str = "",
    ) -> str:
        """Autofill a brand template with data and create a new design (async job).

        Args:
            brand_template_id: Template ID from list_brand_templates.
            data_fields_json: JSON object mapping field names to values, e.g.
                {"headline": {"type": "text", "text": "Summer Sale"}}
            title: Optional title for the created design.
        """
        tid = (brand_template_id or "").strip()
        if not tid:
            return "Provide a brand_template_id."

        try:
            data = json.loads(data_fields_json or "{}")
        except json.JSONDecodeError as exc:
            return f"Invalid data_fields_json: {exc}"

        if not isinstance(data, dict) or not data:
            return "data_fields_json must be a non-empty JSON object."

        body: dict[str, Any] = {
            "brand_template_id": tid,
            "data": data,
        }
        if (title or "").strip():
            body["title"] = title.strip()

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{CANVA_API_BASE}/autofills",
                    headers=headers,
                    json=body,
                    timeout=30,
                )
                resp.raise_for_status()
                job_id = (resp.json().get("job") or {}).get("id")
                if not job_id:
                    return "Autofill job started but no job id was returned."

                job = await _poll_job(
                    client,
                    headers=headers,
                    get_url=f"{CANVA_API_BASE}/autofills/{job_id}",
                    label="Autofill job",
                )
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="autofill job")
        except (TimeoutError, RuntimeError) as exc:
            return str(exc)

        result = job.get("result") or {}
        design = result.get("design") or {}
        if not design:
            return f"Autofill completed but no design in result. Job id: {job.get('id')}"

        return f"Autofill design created.\n\n{_format_design_summary(design)}"

    @tool
    async def export_design(design_id: str, format_type: str = "pdf") -> str:
        """Export a Canva design to a downloadable file (async job).

        Args:
            design_id: Design ID to export.
            format_type: pdf, png, jpg, gif, pptx, mp4, or csv.
        """
        did = (design_id or "").strip()
        if not did:
            return "Provide a design_id."

        fmt = (format_type or "pdf").strip().lower()
        if fmt not in EXPORT_FORMATS:
            return f"Invalid format '{format_type}'. Use one of: {', '.join(sorted(EXPORT_FORMATS))}."

        body = {
            "design_id": did,
            "format": {"type": fmt},
        }

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{CANVA_API_BASE}/exports",
                    headers=headers,
                    json=body,
                    timeout=30,
                )
                resp.raise_for_status()
                job_id = (resp.json().get("job") or {}).get("id")
                if not job_id:
                    return "Export job started but no job id was returned."

                job = await _poll_job(
                    client,
                    headers=headers,
                    get_url=f"{CANVA_API_BASE}/exports/{job_id}",
                    label="Export job",
                )
        except httpx.HTTPStatusError as exc:
            return _canva_error_message(exc, resource="export job")
        except (TimeoutError, RuntimeError) as exc:
            return str(exc)

        urls = job.get("urls") or []
        if not urls:
            return f"Export completed but no download URLs returned. Job id: {job.get('id')}"

        lines = [f"Export ready ({fmt}):"]
        for idx, url in enumerate(urls, start=1):
            lines.append(f"- Page {idx}: {url}")
        return "\n".join(lines)

    return [
        create_design_from_brief,
        create_design,
        create_design_from_brand_template,
        list_designs,
        get_design,
        list_brand_templates,
        get_brand_template_dataset,
        autofill_brand_template,
        export_design,
    ]
