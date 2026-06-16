"""Google Docs agent tools — Drive search + Docs read via user OAuth token.

OAuth: include ``https://www.googleapis.com/auth/documents.readonly`` plus the same Drive
scopes used for the Sheets agent (e.g. ``drive.readonly`` or ``drive.file``). Enable the
**Google Docs API** in Google Cloud Console for the OAuth client project.
"""
from __future__ import annotations

import httpx
from langchain_core.tools import tool

MAX_EXTRACTED_CHARS = 80_000
DOCS_MIME = "application/vnd.google-apps.document"


def _google_error_message(exc: httpx.HTTPStatusError, *, resource: str = "resource") -> str:
    status = exc.response.status_code
    try:
        body = exc.response.json()
        reason = body.get("error", {}).get("message", "")
    except Exception:
        reason = ""

    if status == 401:
        return (
            "ERROR 401 Unauthorized: The Google access token is invalid or expired. "
            "Ask the user to sign out and sign back in with Google to refresh their session."
        )
    if status == 403:
        return (
            f"ERROR 403 Forbidden: {reason}. "
            "This usually means: (1) re-authenticate so Google grants Docs/Drive access, "
            "or (2) Google Docs API or Drive API is not enabled in GCP. "
            "Ensure OAuth scopes include documents.readonly (and Drive) for this app."
        )
    if status == 404:
        return f"ERROR 404 Not Found: The {resource} was not found. {reason}"
    return f"ERROR {status}: {reason or exc}"


def _escape_drive_query_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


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
    """Flatten Docs API body.content (and nested cell content) to plain text."""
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
            # sectionBreak and others: skip

    walk(elements)
    return "".join(chunks).strip()


def _truncate_text(text: str) -> tuple[str, bool]:
    if len(text) <= MAX_EXTRACTED_CHARS:
        return text, False
    return text[:MAX_EXTRACTED_CHARS], True


def make_tools(google_access_token: str) -> list:
    """Create Google Docs / Drive tools bound to the user's Google OAuth access token."""
    _headers = {"Authorization": f"Bearer {google_access_token}"}

    @tool
    async def search_documents(query: str) -> str:
        """Search Google Drive for Google Docs whose title contains the query text.

        Returns document names and IDs (use the ID with get_document).
        """
        q = (query or "").strip()
        if not q:
            return "Provide a non-empty search query (topic or part of the document title)."
        safe = _escape_drive_query_literal(q)
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://www.googleapis.com/drive/v3/files",
                    headers=_headers,
                    params={
                        "q": (
                            f"mimeType='{DOCS_MIME}' and name contains '{safe}' "
                            "and trashed=false"
                        ),
                        "fields": "files(id,name,modifiedTime)",
                        "orderBy": "modifiedTime desc",
                        "pageSize": 10,
                    },
                    timeout=15,
                )
                resp.raise_for_status()
                files = resp.json().get("files", [])
        except httpx.HTTPStatusError as exc:
            return _google_error_message(exc, resource="Drive search")
        if not files:
            return f"No Google Docs found matching '{q}'."
        return "\n".join(f"- {f['name']} (id: {f['id']})" for f in files)

    @tool
    async def list_recent_documents() -> str:
        """List Google Docs in the user's Drive, most recently modified first (up to 20)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://www.googleapis.com/drive/v3/files",
                    headers=_headers,
                    params={
                        "q": f"mimeType='{DOCS_MIME}' and trashed=false",
                        "fields": "files(id,name,modifiedTime)",
                        "orderBy": "modifiedTime desc",
                        "pageSize": 20,
                    },
                    timeout=15,
                )
                resp.raise_for_status()
                files = resp.json().get("files", [])
        except httpx.HTTPStatusError as exc:
            return _google_error_message(exc, resource="Drive list")
        if not files:
            return "No Google Docs found in Drive."
        return "\n".join(f"- {f['name']} (id: {f['id']})" for f in files)

    @tool
    async def get_document(document_id: str) -> str:
        """Download and return the text content of a Google Doc by its document ID.

        Use IDs from search_documents or list_recent_documents. Long documents may be truncated.
        """
        doc_id = (document_id or "").strip()
        if not doc_id:
            return "document_id is required."
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"https://docs.googleapis.com/v1/documents/{doc_id}",
                    headers=_headers,
                    timeout=30,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            return _google_error_message(exc, resource="document")

        title = str(data.get("title") or "Untitled")
        body = data.get("body") or {}
        raw_text = _structural_elements_to_text(body.get("content"))
        text, truncated = _truncate_text(raw_text)
        header = f"Title: {title}\nDocument ID: {doc_id}\n\n"
        if not text:
            return header + "(No extractable text in document body.)"
        note = (
            f"\n\n[Truncated: showing first {MAX_EXTRACTED_CHARS} characters of extracted text.]"
            if truncated
            else ""
        )
        return header + text + note

    return [search_documents, list_recent_documents, get_document]
