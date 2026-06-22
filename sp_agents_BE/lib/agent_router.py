"""Route chat messages to a concrete agent when the user selects ``auto``."""
import json
import logging
import os
import re
_log = logging.getLogger(__name__)

# Agents that ``get_runner`` can instantiate (exclude unknown ids from catalog).
_KNOWN_RUNNERS = frozenset(
    {
        "sheets",
        "google_docs",
        "asana",
        "ghl",
        "semrush",
        "client_agent",
        "seo_brief",
        "microsoft",
        "canva",
    }
)


def _candidate_agents(agents_catalog: list[dict]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for d in agents_catalog:
        if not d.get("enabled", True):
            continue
        aid = str(d.get("id") or "").strip()
        if aid not in _KNOWN_RUNNERS:
            continue
        out.append({
            "id": aid,
            "name": str(d.get("name") or aid),
            "description": str(d.get("description") or "")[:500],
        })
    return out


def _heuristic_route(
    user_message: str,
    *,
    has_google: bool,
    has_microsoft: bool,
    has_asana: bool,
    has_ghl: bool,
    has_semrush: bool,
    has_canva: bool,
    allowed: set[str],
) -> str | None:
    m = (user_message or "").lower()
    if "google_docs" in allowed and has_google:
        if re.search(
            r"\b(google doc|google docs|gdoc)s?\b|docs\.google\.com",
            m,
        ):
            return "google_docs"
    if "sheets" in allowed and has_google:
        if re.search(
            r"\b(sheet|sheets|spreadsheet|google drive|drive folder|workbook|cell |range |"
            r"row \d|column [a-z]|excel|csv import)\b",
            m,
        ):
            return "sheets"
    if "microsoft" in allowed and has_microsoft:
        if re.search(
            r"\b(sharepoint|onedrive|word doc|excel|spreadsheet|workbook)\b",
            m,
        ):
            return "microsoft"
    if "asana" in allowed and has_asana:
        if re.search(
            r"\b(asana|workspace gid|project gid|section gid|my tasks|assignee)\b",
            m,
        ):
            return "asana"
    if "ghl" in allowed and has_ghl:
        if re.search(
            r"\b(ghl|go ?high\s*level|gohighlevel|highlevel|lead\s*connector|leadconnectorhq|"
            r"high\s*level\s*crm|opportunity pipeline|calendar appointment|sub-?account)\b",
            m,
        ):
            return "ghl"
    if "semrush" in allowed and has_semrush:
        if re.search(
            r"\b(semrush|sem rush|keyword overview|organic keywords|paid keywords|backlink|referring domains|"
            r"authority score|domain overview|batch keyword|phrase questions|keyword difficulty|"
            r"serp features|trends api|traffic analytics|execute_report|get_report_schema)\b",
            m,
        ):
            return "semrush"
    if "canva" in allowed and has_canva:
        if re.search(
            r"\b(canva|brand kit|brand template|design template|autofill|social post design|export design)\b",
            m,
        ):
            return "canva"
    if "seo_brief" in allowed:
        if re.search(
            r"\b(seo brief|keyword cluster|content brief|h1 h2 meta)\b",
            m,
        ):
            return "seo_brief"
    if "client_agent" in allowed:
        if re.search(
            r"\b(client|memory|memories|crm|customer|account manager|contract value|"
            r"authorized user|discord channel)\b",
            m,
        ):
            return "client_agent"
    return None


def _fallback_agent(
    allowed: set[str],
    *,
    has_google: bool,
    has_microsoft: bool,
    has_asana: bool,
    has_ghl: bool,
    has_semrush: bool,
    has_canva: bool,
) -> str:
    if "client_agent" in allowed:
        return "client_agent"
    if "sheets" in allowed and has_google:
        return "sheets"
    if "microsoft" in allowed and has_microsoft:
        return "microsoft"
    if "asana" in allowed and has_asana:
        return "asana"
    if "ghl" in allowed and has_ghl:
        return "ghl"
    if "semrush" in allowed and has_semrush:
        return "semrush"
    if "canva" in allowed and has_canva:
        return "canva"
    if "seo_brief" in allowed:
        return "seo_brief"
    return next(iter(sorted(allowed))) if allowed else "client_agent"


async def _openai_route(
    user_message: str,
    *,
    has_google: bool,
    has_microsoft: bool,
    has_asana: bool,
    has_ghl: bool,
    has_semrush: bool,
    has_canva: bool,
    candidates: list[dict[str, str]],
) -> str:
    from openai import AsyncOpenAI

    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("no OpenAI key")

    allowed_ids = [c["id"] for c in candidates]
    catalog_text = "\n".join(
        f"- `{c['id']}` — {c['name']}: {c['description']}" for c in candidates
    )
    model = (os.environ.get("AGENT_ROUTER_MODEL") or "gpt-4o-mini").strip()

    sys = (
        "You pick exactly one agent_id for the next chat turn. Output ONLY compact JSON: "
        '{"agent_id":"<id>"} no other text.'
    )
    user = (
        f"Available agents:\n{catalog_text}\n\n"
        f"Rules:\n"
        f"- User has Google token for Sheets and Google Docs tools: {has_google}. If they need "
        f"Sheets, Docs, or Drive but this is false, pick `client_agent` (or another agent) — NOT "
        f"`sheets` or `google_docs`.\n"
        f"- User has Microsoft token for OneDrive/SharePoint tools: {has_microsoft}. If they need "
        f"SharePoint, Word, or Excel but this is false, do NOT pick `microsoft`.\n"
        f"- Asana API configured on server: {has_asana}. If they need Asana but this is false, do NOT pick "
        f"`asana`.\n"
        f"- User has Microsoft token for OneDrive/Excel/Teams tools: {has_microsoft}. If false, do NOT pick "
        f"`microsoft`.\n"
        f"- HighLevel (GHL) Private Integration Token on server: {has_ghl}. If they need GoHighLevel / Lead Connector "
        f"but this is false, do NOT pick `ghl`.\n"
        f"- Semrush API key on server (MCP): {has_semrush}. If they need live Semrush SEO/Trends report data but this "
        f"is false, do NOT pick `semrush`.\n"
        f"- Canva access token on server: {has_canva}. If they need design/template/export work but this "
        f"is false, do NOT pick `canva`.\n"
        f"- agent_id MUST be one of: {allowed_ids}\n"
        f"- For general questions, client/memory/CRM topics, or when unsure, prefer `client_agent`.\n"
        f"- For **structured SEO content brief** generation (outline/H1/meta), prefer `seo_brief`. For **Semrush "
        f"metrics/reports** (keywords, backlinks, domain overview), prefer `semrush` when available.\n\n"
        f"User message:\n{(user_message or '').strip()[:6000]}"
    )

    client = AsyncOpenAI(api_key=key)
    resp = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": sys},
            {"role": "user", "content": user},
        ],
        max_tokens=80,
        temperature=0,
    )
    raw = (resp.choices[0].message.content or "").strip()
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        raise ValueError("router: no JSON in response")
    data = json.loads(m.group(0))
    aid = str(data.get("agent_id") or "").strip()
    if aid not in allowed_ids:
        raise ValueError(f"router: invalid agent_id {aid!r}")
    if aid in ("sheets", "google_docs") and not has_google:
        raise ValueError("router: google workspace agent without google token")
    if aid == "microsoft" and not has_microsoft:
        raise ValueError("router: microsoft agent without microsoft token")
    if aid == "asana" and not has_asana:
        raise ValueError("router: asana without token")
    if aid == "ghl" and not has_ghl:
        raise ValueError("router: ghl without pit")
    if aid == "semrush" and not has_semrush:
        raise ValueError("router: semrush without api key")
    if aid == "canva" and not has_canva:
        raise ValueError("router: canva without token")
    return aid


async def resolve_agent_for_message(
    user_message: str,
    *,
    has_google: bool,
    has_microsoft: bool,
    has_asana: bool,
    has_ghl: bool,
    has_semrush: bool,
    has_canva: bool,
    agents_catalog: list[dict],
) -> str:
    """Pick a concrete ``agent_id`` for Auto mode."""
    candidates = _candidate_agents(agents_catalog)
    allowed = {c["id"] for c in candidates}
    if not allowed:
        _log.warning("agent_router: no routable agents in catalog; using client_agent")
        return "client_agent"
    if len(allowed) == 1:
        return next(iter(allowed))

    quick = _heuristic_route(
        user_message,
        has_google=has_google,
        has_microsoft=has_microsoft,
        has_asana=has_asana,
        has_ghl=has_ghl,
        has_semrush=has_semrush,
        has_canva=has_canva,
        allowed=allowed,
    )
    if quick:
        return quick

    try:
        return await _openai_route(
            user_message,
            has_google=has_google,
            has_microsoft=has_microsoft,
            has_asana=has_asana,
            has_ghl=has_ghl,
            has_semrush=has_semrush,
            has_canva=has_canva,
            candidates=candidates,
        )
    except Exception as e:
        _log.warning("agent_router: router model failed (%s); using fallback", e)
        return _fallback_agent(
            allowed,
            has_google=has_google,
            has_microsoft=has_microsoft,
            has_asana=has_asana,
            has_ghl=has_ghl,
            has_semrush=has_semrush,
            has_canva=has_canva,
        )
