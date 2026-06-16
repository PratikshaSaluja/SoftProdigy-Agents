"""Google Sheets agent tools — Drive search + Sheets read/write via user OAuth token."""
import httpx
from langchain_core.tools import tool


def _google_error_message(exc: httpx.HTTPStatusError) -> str:
    """Convert a Google API HTTP error into a human-readable message for the agent."""
    status = exc.response.status_code
    # Try to get Google's error reason from the response body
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
            "This usually means: (1) the user needs to sign out and sign back in so Google "
            "can grant Drive/Sheets access, or (2) the Google Drive API or Sheets API is not "
            "enabled in the GCP project. Ask the user to re-authenticate."
        )
    if status == 404:
        return f"ERROR 404 Not Found: The spreadsheet or range was not found. {reason}"
    return f"ERROR {status}: {reason or exc}"


def make_tools(google_access_token: str) -> list:
    """Create Sheets/Drive tools bound to the user's Google OAuth access token."""
    _headers = {"Authorization": f"Bearer {google_access_token}"}

    @tool
    async def search_spreadsheets(query: str) -> str:
        """Search the user's Google Drive for spreadsheets whose name contains the query.

        Returns a list of matching spreadsheet names and their IDs.
        """
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://www.googleapis.com/drive/v3/files",
                    headers=_headers,
                    params={
                        "q": (
                            "mimeType='application/vnd.google-apps.spreadsheet'"
                            f" and name contains '{query}'"
                            " and trashed=false"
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
            return _google_error_message(exc)
        if not files:
            return f"No spreadsheets found matching '{query}'."
        return "\n".join(f"- {f['name']} (id: {f['id']})" for f in files)

    @tool
    async def search_all_spreadsheets() -> str:
        """List all Google Sheets in the user's Drive (most recently modified first, up to 20).

        Use this when the user asks to list all sheets or doesn't know the sheet name.
        """
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://www.googleapis.com/drive/v3/files",
                    headers=_headers,
                    params={
                        "q": "mimeType='application/vnd.google-apps.spreadsheet' and trashed=false",
                        "fields": "files(id,name,modifiedTime)",
                        "orderBy": "modifiedTime desc",
                        "pageSize": 20,
                    },
                    timeout=15,
                )
                resp.raise_for_status()
                files = resp.json().get("files", [])
        except httpx.HTTPStatusError as exc:
            return _google_error_message(exc)
        if not files:
            return "No Google Sheets found in Drive."
        return "\n".join(f"- {f['name']} (id: {f['id']})" for f in files)

    @tool
    async def get_spreadsheet_info(spreadsheet_id: str) -> str:
        """Get metadata for a spreadsheet: title and list of sheet/tab names with their row counts.

        Use this before reading to discover available sheet names and their sizes.
        """
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}",
                    headers=_headers,
                    params={"fields": "properties.title,sheets.properties"},
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as exc:
            return _google_error_message(exc)
        title = data.get("properties", {}).get("title", "Unknown")
        sheets = data.get("sheets", [])
        sheet_info = "\n".join(
            f"  - '{s['properties']['title']}'"
            f" ({s['properties']['gridProperties']['rowCount']} rows,"
            f" {s['properties']['gridProperties']['columnCount']} cols)"
            for s in sheets
        )
        return f"Spreadsheet: {title}\nSheets:\n{sheet_info}"

    @tool
    async def read_sheet_range(spreadsheet_id: str, range_notation: str) -> str:
        """Read values from a Google Sheet using A1 notation (e.g. 'Sheet1!A1:E20' or 'A:Z').

        Returns rows as tab-separated lines. First row is usually the header.
        """
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}"
                    f"/values/{range_notation}",
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                values = resp.json().get("values", [])
        except httpx.HTTPStatusError as exc:
            return _google_error_message(exc)
        if not values:
            return "No data found in the specified range."
        return "\n".join("\t".join(str(c) for c in row) for row in values)

    @tool
    async def write_sheet_range(
        spreadsheet_id: str, range_notation: str, rows: list[list[str]]
    ) -> str:
        """Write values to a Google Sheet range using A1 notation.

        rows is a list of rows, each row is a list of cell values (strings).
        Example: rows=[["Name","Age"],["Alice","30"]]
        """
        body = {"values": rows}
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.put(
                    f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}"
                    f"/values/{range_notation}",
                    headers={**_headers, "Content-Type": "application/json"},
                    params={"valueInputOption": "USER_ENTERED"},
                    json=body,
                    timeout=15,
                )
                resp.raise_for_status()
                result = resp.json()
        except httpx.HTTPStatusError as exc:
            return _google_error_message(exc)
        updated = result.get("updatedCells", 0)
        return f"Successfully wrote {updated} cells to {range_notation}."

    return [
        search_spreadsheets,
        search_all_spreadsheets,
        get_spreadsheet_info,
        read_sheet_range,
        write_sheet_range,
    ]
