"""
LangChain tool definitions for the SEO Brief Agent.
Inner HTTP functions are @traceable for nested LangSmith spans.
"""
import os
from typing import List, Optional

import requests
from dotenv import load_dotenv
from langchain_core.tools import tool
from langsmith import traceable

load_dotenv()

SEMRUSH_API_KEY = os.getenv("SEMRUSH_API_KEY", "")
# When true (default), SEMrush HTTP is skipped; use real API only with SEMRUSH_API_MOCK=false
SEMRUSH_API_MOCK = os.getenv("SEMRUSH_API_MOCK", "true").strip().lower() in (
    "1",
    "true",
    "yes",
)
ASANA_ACCESS_TOKEN = os.getenv("ASANA_ACCESS_TOKEN", "")
ASANA_PROJECT_GID = os.getenv("ASANA_PROJECT_GID", "")


def _safe_int(val: str) -> Optional[int]:
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def _safe_float(val: str) -> Optional[float]:
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _mock_keyword_overview(keywords: List[str], database: str) -> dict:
    truncated = keywords[:100]
    results = []
    for i, kw in enumerate(truncated):
        h = abs(hash((kw, database))) % 10_000
        results.append({
            "keyword": kw,
            "volume": 800 + h,
            "difficulty": 25 + (h % 50),
            "cpc": round(0.5 + (h % 300) / 100.0, 2),
        })
    return {"keywords": results, "_mock": True}


def _mock_related_keywords(seed_keyword: str, database: str, limit: int) -> dict:
    suffixes = (
        " guide", " examples", " best practices", " tips", " vs alternatives",
        " for beginners", " checklist", " template", " strategy",
    )
    rows = []
    for j in range(min(limit, len(suffixes) + 5)):
        if j < len(suffixes):
            phrase = f"{seed_keyword}{suffixes[j]}"
        else:
            phrase = f"{seed_keyword} idea {j}"
        h = abs(hash((phrase, database))) % 8000
        rows.append({
            "keyword": phrase.strip(),
            "volume": 400 + h,
            "difficulty": 20 + (h % 45),
        })
    return {"related_keywords": rows, "_mock": True}


@traceable(name="semrush_keyword_overview", run_type="tool")
def _fetch_keyword_overview(keywords: List[str], database: str) -> dict:
    truncated = keywords[:100]
    if SEMRUSH_API_MOCK:
        return _mock_keyword_overview(truncated, database)
    params = {
        "type": "phrase_these",
        "key": SEMRUSH_API_KEY,
        "phrase": ";".join(truncated),
        "database": database,
        "export_columns": "Ph,Nq,Kd,Cp",
        "display_limit": len(truncated),
    }
    resp = requests.get("https://api.semrush.com/", params=params, timeout=15)
    resp.raise_for_status()
    results = []
    for line in resp.text.strip().splitlines()[1:]:
        parts = line.split(";")
        if len(parts) >= 4:
            results.append({
                "keyword": parts[0],
                "volume": _safe_int(parts[1]),
                "difficulty": _safe_int(parts[2]),
                "cpc": _safe_float(parts[3]),
            })
    return {"keywords": results}


@traceable(name="semrush_related_keywords", run_type="tool")
def _fetch_related_keywords(seed_keyword: str, database: str, limit: int) -> dict:
    if SEMRUSH_API_MOCK:
        return _mock_related_keywords(seed_keyword, database, limit)
    params = {
        "type": "phrase_related",
        "key": SEMRUSH_API_KEY,
        "phrase": seed_keyword,
        "database": database,
        "export_columns": "Ph,Nq,Kd",
        "display_limit": limit,
    }
    resp = requests.get("https://api.semrush.com/", params=params, timeout=15)
    resp.raise_for_status()
    results = []
    for line in resp.text.strip().splitlines()[1:]:
        parts = line.split(";")
        if len(parts) >= 3:
            results.append({
                "keyword": parts[0],
                "volume": _safe_int(parts[1]),
                "difficulty": _safe_int(parts[2]),
            })
    return {"related_keywords": results}


@traceable(name="asana_create_task", run_type="tool")
def _post_asana_task(name: str, notes: str) -> dict:
    resp = requests.post(
        "https://app.asana.com/api/1.0/tasks",
        json={"data": {"name": name, "notes": notes, "projects": [ASANA_PROJECT_GID]}},
        headers={"Authorization": f"Bearer {ASANA_ACCESS_TOKEN}"},
        timeout=15,
    )
    resp.raise_for_status()
    return {"task_gid": resp.json()["data"]["gid"]}


@tool
def get_keyword_overview(keywords: List[str], database: str = "us") -> dict:
    """
    Fetch SEMrush metrics (volume, keyword difficulty, CPC) for a list of keywords.

    Args:
        keywords: List of keywords to look up (max 100).
        database: SEMrush regional database code, e.g. 'us', 'uk', 'au'.
    """
    if not SEMRUSH_API_MOCK and not SEMRUSH_API_KEY:
        raise EnvironmentError("SEMRUSH_API_KEY is not set")
    return _fetch_keyword_overview(keywords, database)


@tool
def get_related_keywords(seed_keyword: str, database: str = "us", limit: int = 20) -> dict:
    """
    Expand a seed keyword into a related-phrase cluster using SEMrush.

    Args:
        seed_keyword: The primary keyword to expand.
        database: SEMrush regional database code.
        limit: Max related keywords to return.
    """
    if not SEMRUSH_API_MOCK and not SEMRUSH_API_KEY:
        raise EnvironmentError("SEMRUSH_API_KEY is not set")
    return _fetch_related_keywords(seed_keyword, database, limit)


@tool
def create_asana_task(name: str, notes: str) -> dict:
    """
    Create a task in the configured Asana project and return its GID.

    Args:
        name: Task name / title.
        notes: Full task description / brief content.
    """
    if not ASANA_ACCESS_TOKEN:
        raise EnvironmentError("ASANA_ACCESS_TOKEN is not set")
    if not ASANA_PROJECT_GID:
        raise EnvironmentError("ASANA_PROJECT_GID is not set")
    return _post_asana_task(name, notes)


TOOLS = [get_keyword_overview, get_related_keywords, create_asana_task]
