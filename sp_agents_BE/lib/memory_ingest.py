"""Fetch source text for client memories and build chunks for Pinecone (Sheets, Docs, web, plain text)."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote

import httpx

_log = logging.getLogger(__name__)

# Fixed-size chunking for Docs / web (characters).
DOC_CHUNK_CHARS = 1800
DOC_CHUNK_OVERLAP = 200

# Pinecone metadata per-vector limit is tight; keep stored snippet bounded.
PINECONE_CHUNK_TEXT_MAX = 8000

MemorySourceKind = Literal["text", "google_sheet", "google_doc", "web_link"]


@dataclass(frozen=True)
class TextChunk:
    """One embeddable unit: full text for embedding + optional structural hints."""

    text: str
    chunk_key: str
    sheet_tab: str | None = None
    row_number: int | None = None
    chunk_index: int | None = None
    char_start: int | None = None
    char_end: int | None = None


_SPREADSHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]+)")
_DOC_ID_RE = re.compile(r"/document/d/([a-zA-Z0-9-_]+)")
_RAW_ID_RE = re.compile(r"^[a-zA-Z0-9-_]{30,}$")


def normalize_spreadsheet_id(ref: str) -> str:
    s = (ref or "").strip()
    m = _SPREADSHEET_ID_RE.search(s)
    if m:
        return m.group(1)
    if _RAW_ID_RE.match(s):
        return s
    return s


def normalize_document_id(ref: str) -> str:
    s = (ref or "").strip()
    m = _DOC_ID_RE.search(s)
    if m:
        return m.group(1)
    if _RAW_ID_RE.match(s):
        return s
    return s


def _quote_sheet_range_tab(title: str) -> str:
    """Escape sheet title for A1 notation (e.g. 'My Sheet'!A1)."""
    t = title.replace("'", "''")
    return f"'{t}'"


def _paragraph_to_text(paragraph: dict) -> str:
    parts: list[str] = []
    if paragraph.get("bullet"):
        parts.append("• ")
    for el in paragraph.get("elements", []):
        tr = el.get("textRun")
        if tr and "content" in tr:
            parts.append(str(tr["content"]))
    return "".join(parts)


def _structural_elements_to_text(elements: list | None) -> str:
    if not elements:
        return ""

    chunks: list[str] = []

    def walk(el_list: list) -> None:
        for el in el_list:
            if "paragraph" in el:
                text = _paragraph_to_text(el["paragraph"]).rstrip()
                if text:
                    chunks.append(text)
                    chunks.append("\n\n")
            elif "table" in el:
                for row in el["table"].get("tableRows", []):
                    cells_out: list[str] = []
                    for cell in row.get("tableCells", []):
                        inner = _structural_elements_to_text(cell.get("content")).replace(
                            "\n", " "
                        )
                        cells_out.append(inner.strip())
                    chunks.append("\t".join(cells_out) + "\n")
                chunks.append("\n")
            elif "tableOfContents" in el:
                walk(el["tableOfContents"].get("content") or [])

    walk(elements)
    return "".join(chunks).strip()


def fixed_size_chunks(text: str, chunk_size: int, overlap: int) -> list[tuple[str, int, int]]:
    """Return (chunk, char_start, char_end) with UTF-8-safe character indexing."""
    t = (text or "").strip()
    if not t:
        return []
    if chunk_size <= 0:
        return [(t, 0, len(t))]
    step = max(1, chunk_size - max(0, overlap))
    out: list[tuple[str, int, int]] = []
    i = 0
    n = len(t)
    while i < n:
        end = min(i + chunk_size, n)
        out.append((t[i:end], i, end))
        if end >= n:
            break
        i += step
    return out


def html_to_text(html: str) -> str:
    """Best-effort HTML to plain text without extra dependencies."""
    raw = re.sub(r"(?is)<script.*?>.*?</script>", " ", html)
    raw = re.sub(r"(?is)<style.*?>.*?</style>", " ", raw)
    raw = re.sub(r"(?is)<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?is)</p>", "\n\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"[ \t\r\f\v]+", " ", raw).replace("\n ", "\n").strip()


async def fetch_web_text(url: str, *, timeout: float = 20.0) -> str:
    headers = {"User-Agent": "SPAgents-MemoryIndexer/1.0"}
    async with httpx.AsyncClient(follow_redirects=True) as client:
        resp = await client.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        ctype = (resp.headers.get("content-type") or "").lower()
        body = resp.text
        if "html" in ctype or body.lstrip().startswith("<"):
            return html_to_text(body)
        return body.strip()


async def fetch_google_doc_plaintext(document_id: str, access_token: str) -> str:
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"https://docs.googleapis.com/v1/documents/{document_id}",
            headers=headers,
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
    title = str(data.get("title") or "Untitled")
    body = data.get("body") or {}
    raw_text = _structural_elements_to_text(body.get("content"))
    return f"Title: {title}\nDocument ID: {document_id}\n\n{raw_text}".strip()


async def fetch_google_sheet_chunks(
    spreadsheet_id: str, access_token: str
) -> list[TextChunk]:
    """One chunk per data row with all columns; includes tab name and headers on each chunk."""
    sid = normalize_spreadsheet_id(spreadsheet_id)
    headers = {"Authorization": f"Bearer {access_token}"}
    out: list[TextChunk] = []
    async with httpx.AsyncClient() as client:
        meta = await client.get(
            f"https://sheets.googleapis.com/v4/spreadsheets/{sid}",
            headers=headers,
            params={"fields": "sheets(properties(sheetId,title))"},
            timeout=30.0,
        )
        meta.raise_for_status()
        sheets = (meta.json().get("sheets") or []) if meta.content else []
        for sh in sheets:
            props = (sh.get("properties") or {})
            tab_title = str(props.get("title") or "Sheet1")
            safe_tab = _quote_sheet_range_tab(tab_title)
            range_a1 = f"{safe_tab}!A1:ZZ5000"
            enc = quote(range_a1, safe="")
            vr = await client.get(
                f"https://sheets.googleapis.com/v4/spreadsheets/{sid}/values/{enc}",
                headers=headers,
                timeout=60.0,
            )
            vr.raise_for_status()
            rows = vr.json().get("values") or []
            if not rows:
                continue
            header_cells = [str(c).strip() for c in rows[0]]
            headers_line = ", ".join(header_cells)
            for r_idx, row in enumerate(rows[1:], start=2):
                extended = list(row) + [""] * max(0, len(header_cells) - len(row))
                pairs: list[str] = []
                for col_name, cell in zip(header_cells, extended[: len(header_cells)]):
                    cell_s = str(cell).strip() if cell is not None else ""
                    if col_name or cell_s:
                        pairs.append(f"{col_name}: {cell_s}")
                body = "\n".join(pairs)
                text = (
                    f"Sheet: {tab_title}\nRow: {r_idx}\nHeaders: {headers_line}\n\n{body}"
                ).strip()
                if not body and not any(header_cells):
                    continue
                key = f"{re.sub(r'[^a-zA-Z0-9_-]+', '_', tab_title)[:40]}_r{r_idx}"
                out.append(
                    TextChunk(
                        text=text,
                        chunk_key=key,
                        sheet_tab=tab_title,
                        row_number=r_idx,
                    )
                )
    return out


async def build_chunks_for_write(
    *,
    source_kind: MemorySourceKind,
    source_ref: str,
    google_access_token: str | None,
) -> list[TextChunk]:
    ref = (source_ref or "").strip()
    if source_kind == "text":
        if not ref:
            return []
        return [
            TextChunk(text=ref, chunk_key="t0", chunk_index=0, char_start=0, char_end=len(ref))
        ]

    if source_kind == "google_sheet":
        token = (google_access_token or "").strip()
        if not token:
            raise ValueError("Google access token required for google_sheet")
        return await fetch_google_sheet_chunks(ref, token)

    if source_kind == "google_doc":
        token = (google_access_token or "").strip()
        if not token:
            raise ValueError("Google access token required for google_doc")
        doc_id = normalize_document_id(ref)
        plain = await fetch_google_doc_plaintext(doc_id, token)
        parts = fixed_size_chunks(plain, DOC_CHUNK_CHARS, DOC_CHUNK_OVERLAP)
        return [
            TextChunk(
                text=p[0],
                chunk_key=f"d{i}",
                chunk_index=i,
                char_start=p[1],
                char_end=p[2],
            )
            for i, p in enumerate(parts)
        ]

    if source_kind == "web_link":
        if not ref.startswith(("http://", "https://")):
            raise ValueError("web_link must be http(s)")
        plain = await fetch_web_text(ref)
        parts = fixed_size_chunks(plain, DOC_CHUNK_CHARS, DOC_CHUNK_OVERLAP)
        return [
            TextChunk(
                text=p[0],
                chunk_key=f"w{i}",
                chunk_index=i,
                char_start=p[1],
                char_end=p[2],
            )
            for i, p in enumerate(parts)
        ]

    raise ValueError(f"Unknown source_kind: {source_kind}")


def clip_for_pinecone_metadata(text: str) -> str:
    t = text or ""
    if len(t) <= PINECONE_CHUNK_TEXT_MAX:
        return t
    return t[: PINECONE_CHUNK_TEXT_MAX - 1] + "…"
