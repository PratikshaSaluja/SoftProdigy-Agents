import io
import base64
import logging
import httpx
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

try:
    import docx
except ImportError:
    docx = None

MAX_EXTRACTED_CHARS = 80_000


def _microsoft_error_message(exc: httpx.HTTPStatusError, *, resource: str = "resource") -> str:
    status = exc.response.status_code
    try:
        body = exc.response.json()
        reason = body.get("error", {}).get("message", "")
    except Exception:
        reason = ""

    if status == 401:
        return (
            "ERROR 401 Unauthorized: The Microsoft access token is invalid or expired. "
            "Ask the user to sign out and sign back in with Microsoft to refresh their session."
        )
    if status == 403:
        return (
            f"ERROR 403 Forbidden: {reason}. "
            "Ensure OAuth scopes include Files.ReadWrite.All for this app."
        )
    if status == 404:
        return f"ERROR 404 Not Found: The {resource} was not found. {reason}"
    return f"ERROR {status}: {reason or exc}"


def _truncate_text(text: str) -> tuple[str, bool]:
    if len(text) <= MAX_EXTRACTED_CHARS:
        return text, False
    return text[:MAX_EXTRACTED_CHARS], True


def _encode_sharepoint_link(url: str) -> str:
    """Encode a SharePoint sharing URL to the format required by MS Graph API."""
    encoded_b64 = base64.b64encode(url.encode("utf-8")).decode("utf-8")
    return "u!" + encoded_b64.rstrip("=").replace("/", "_").replace("+", "-")


def make_tools(microsoft_access_token: str) -> list:
    """Create Microsoft Graph API tools bound to the user's Microsoft OAuth access token."""
    _headers = {"Authorization": f"Bearer {microsoft_access_token}"}

    @tool
    async def search_drive_items(query: str) -> str:
        """Search the user's Microsoft OneDrive for files matching the query.
        
        Returns document names, IDs, and MIME types. Use the ID with get_word_document or Excel tools.
        """
        q = (query or "").strip()
        if not q:
            return "Provide a non-empty search query."
        try:
            url = f"https://graph.microsoft.com/v1.0/me/drive/root/search(q='{q}')"
            logger.info("microsoft search_drive_items request: %s", url)
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    url,
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                files = resp.json().get("value", [])
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="OneDrive search")
            
        if not files:
            return f"No OneDrive items found matching '{q}'."
            
        return "\n".join(
            f"- {f.get('name', 'Unknown')} (id: {f['id']}) [type: {f.get('file', {}).get('mimeType', 'unknown')}]"
            for f in files
            if "file" in f
        )

    @tool
    async def resolve_sharepoint_link(url: str) -> str:
        """Resolve a raw SharePoint or OneDrive sharing link into a Microsoft drive item ID.
        
        Use this when the user pastes a raw web link to a document. Pass the returned ID to get_word_document or Excel tools.
        """
        link = (url or "").strip()
        if not link:
            return "Provide a valid SharePoint or OneDrive sharing link."
            
        encoded_url = _encode_sharepoint_link(link)
        try:
            api_url = f"https://graph.microsoft.com/v1.0/shares/{encoded_url}/driveItem"
            logger.info("microsoft resolve_sharepoint_link request: %s", api_url)
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    api_url,
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="SharePoint link")
            
        item_id = data.get("id")
        name = data.get("name", "Unknown")
        if not item_id:
            return "Could not extract an item ID from this link."
            
        return f"Successfully resolved link. Name: {name}, Item ID: {item_id}"

    @tool
    async def get_word_document(item_id: str) -> str:
        """Download and return the text content of a Microsoft Word document (.docx) by its ID.
        
        Use IDs from search_drive_items. Long documents may be truncated.
        """
        if not docx:
            return "ERROR: python-docx library is not installed on the server."
            
        doc_id = (item_id or "").strip()
        if not doc_id:
            return "item_id is required."
            
        try:
            logger.info("microsoft get_word_document: %s", doc_id)
            async with httpx.AsyncClient(follow_redirects=True) as client:
                # 1. Get metadata
                meta_resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/me/drive/items/{doc_id}",
                    headers=_headers,
                    timeout=15,
                )
                meta_resp.raise_for_status()
                title = meta_resp.json().get("name", "Unknown")

                # 2. Get content
                resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/me/drive/items/{doc_id}/content",
                    headers=_headers,
                    timeout=30,
                )
                resp.raise_for_status()
                file_bytes = resp.content
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="Word document")

        try:
            doc = docx.Document(io.BytesIO(file_bytes))
            raw_text = "\n\n".join([p.text for p in doc.paragraphs])
        except Exception as e:
            return f"ERROR parsing Word document: {str(e)}"

        text, truncated = _truncate_text(raw_text)
        header = f"Title: {title}\nDocument ID: {doc_id}\n\n"
        if not text.strip():
            return header + "(No extractable text in document.)"
        note = (
            f"\n\n[Truncated: showing first {MAX_EXTRACTED_CHARS} characters of extracted text.]"
            if truncated
            else ""
        )
        return header + text + note

    @tool
    async def get_excel_workbook_info(item_id: str) -> str:
        """Get metadata for an Excel spreadsheet: title and list of sheet names.
        
        Use this before reading to discover available sheet names.
        """
        try:
            logger.info("microsoft get_excel_workbook_info: %s", item_id)
            async with httpx.AsyncClient() as client:
                # Get meta for name
                meta_resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/me/drive/items/{item_id}",
                    headers=_headers,
                    timeout=15,
                )
                meta_resp.raise_for_status()
                title = meta_resp.json().get("name", "Unknown")

                # Get worksheets
                ws_resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/me/drive/items/{item_id}/workbook/worksheets",
                    headers=_headers,
                    timeout=15,
                )
                ws_resp.raise_for_status()
                sheets = ws_resp.json().get("value", [])
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="Excel workbook")
            
        sheet_info = "\n".join(
            f"  - '{s['name']}' (id: {s['id']})"
            for s in sheets
        )
        return f"Workbook: {title}\nSheets:\n{sheet_info}"

    @tool
    async def read_excel_range(item_id: str, sheet_name: str, range_address: str) -> str:
        """Read values from an Excel Sheet using A1 notation (e.g. 'A1:E20').
        
        Returns rows as tab-separated lines. First row is usually the header.
        """
        try:
            logger.info("microsoft read_excel_range: item_id=%s sheet=%s range=%s", item_id, sheet_name, range_address)
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/me/drive/items/{item_id}"
                    f"/workbook/worksheets/{sheet_name}/range(address='{range_address}')",
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="Excel range")
            
        values = data.get("text", [])
        if not values:
            return "No data found in the specified range."
        return "\n".join("\t".join(str(c) for c in row) for row in values)

    @tool
    async def write_excel_range(
        item_id: str, sheet_name: str, range_address: str, rows: list[list[str]]
    ) -> str:
        """Write values to an Excel Sheet range using A1 notation.
        
        rows is a list of rows, each row is a list of cell values (strings).
        Example: rows=[["Name","Age"],["Alice","30"]]
        """
        body = {"values": rows}
        try:
            logger.info("microsoft write_excel_range: item_id=%s sheet=%s range=%s", item_id, sheet_name, range_address)
            async with httpx.AsyncClient() as client:
                resp = await client.patch(
                    f"https://graph.microsoft.com/v1.0/me/drive/items/{item_id}"
                    f"/workbook/worksheets/{sheet_name}/range(address='{range_address}')",
                    headers={**_headers, "Content-Type": "application/json"},
                    json=body,
                    timeout=15,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="Excel write range")
            
        return f"Successfully wrote {len(rows)} rows to {sheet_name}!{range_address}."

    @tool
    async def list_teams() -> str:
        """List Microsoft Teams that the current user can access."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://graph.microsoft.com/v1.0/me/joinedTeams",
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                rows = resp.json().get("value", [])
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="Teams list")
        if not rows:
            return "No teams found for this user."
        return "\n".join(f"- {r.get('displayName', 'Unknown')} (team_id: {r.get('id', '')})" for r in rows)

    @tool
    async def list_team_channels(team_id: str) -> str:
        """List channels for a given Microsoft Team id."""
        tid = (team_id or "").strip()
        if not tid:
            return "team_id is required."
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/teams/{tid}/channels",
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                rows = resp.json().get("value", [])
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="Teams channels")
        if not rows:
            return "No channels found for this team."
        return "\n".join(f"- {r.get('displayName', 'Unknown')} (channel_id: {r.get('id', '')})" for r in rows)

    @tool
    async def post_channel_message(
        team_id: str,
        channel_id: str,
        content: str,
        image_url: str | None = None,
    ) -> str:
        """Post a message to a Microsoft Teams channel, optionally with an image URL."""
        tid = (team_id or "").strip()
        cid = (channel_id or "").strip()
        text = (content or "").strip()
        if not tid or not cid or not text:
            return "team_id, channel_id, and content are required."
        html = text
        if image_url and image_url.strip():
            url = image_url.strip()
            html = f"{html}<br/><img src=\"{url}\" alt=\"image\" />"
        body = {"body": {"contentType": "html", "content": html}}
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"https://graph.microsoft.com/v1.0/teams/{tid}/channels/{cid}/messages",
                    headers={**_headers, "Content-Type": "application/json"},
                    json=body,
                    timeout=20,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            return _microsoft_error_message(exc, resource="Teams post message")
        return f"Message posted successfully (message_id: {data.get('id', '')})."

    return [
        search_drive_items,
        resolve_sharepoint_link,
        get_word_document,
        get_excel_workbook_info,
        read_excel_range,
        write_excel_range,
        list_teams,
        list_team_channels,
        post_channel_message,
    ]
