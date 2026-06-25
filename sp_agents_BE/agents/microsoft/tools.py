import io
import base64
import logging
import os
import datetime
import uuid
import httpx
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

try:
    import docx
except ImportError:
    docx = None

MAX_EXTRACTED_CHARS = 80_000


def _microsoft_error_message(exc: Exception, *, resource: str = "resource") -> str:
    if isinstance(exc, httpx.HTTPStatusError):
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
    else:
        return f"Network Error ({resource}): {str(exc) or type(exc).__name__}"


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
        
        Returns document names, item IDs, drive IDs, and MIME types. Use the item ID and drive ID with get_word_document or Excel tools.
        """
        q = (query or "").strip()
        if not q:
            return "Provide a non-empty search query."
        try:
            url = f"https://graph.microsoft.com/v1.0/me/drive/root/search(q='{q}')"
            logger.info("microsoft search_drive_items request: %s", url)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                resp = await client.get(
                    url,
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                files = resp.json().get("value", [])
        except Exception as exc:
            return _microsoft_error_message(exc, resource="OneDrive search")
            
        if not files:
            return f"No OneDrive items found matching '{q}'."
            
        return "\n".join(
            f"- {f.get('name', 'Unknown')} (item_id: {f['id']}, drive_id: {f.get('parentReference', {}).get('driveId', 'unknown')}) [type: {f.get('file', {}).get('mimeType', 'unknown')}]"
            for f in files
            if "file" in f
        )

    @tool
    async def resolve_sharepoint_link(url: str) -> str:
        """Resolve a raw SharePoint or OneDrive sharing link into a Microsoft drive item ID.
        
        Use this when the user pastes a raw web link to a document. Pass the returned item ID and drive ID to get_word_document or Excel tools.
        """
        link = (url or "").strip()
        if not link:
            return "Provide a valid SharePoint or OneDrive sharing link."
            
        encoded_url = _encode_sharepoint_link(link)
        try:
            api_url = f"https://graph.microsoft.com/v1.0/shares/{encoded_url}/driveItem"
            logger.info("microsoft resolve_sharepoint_link request: %s", api_url)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                resp = await client.get(
                    api_url,
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return _microsoft_error_message(exc, resource="SharePoint link")
            
        item_id = data.get("id")
        name = data.get("name", "Unknown")
        drive_id = data.get("parentReference", {}).get("driveId", "unknown")
        if not item_id:
            return "Could not extract an item ID from this link."
            
        return f"Successfully resolved link. Name: {name}, Item ID: {item_id}, Drive ID: {drive_id}"

    @tool
    async def get_drive_item_download_url(drive_id: str, item_id: str) -> str:
        """Get the direct download URL for a file in OneDrive/SharePoint.
        
        This URL provides direct, pre-authenticated access to the raw file (like an image).
        Use this to convert a OneDrive file into a direct image URL for the Teams webhook.
        """
        try:
            logger.info("microsoft get_drive_item_download_url: item_id=%s", item_id)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}",
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return _microsoft_error_message(exc, resource="Drive item")
            
        download_url = data.get("@microsoft.graph.downloadUrl")
        if not download_url:
            return "Could not find a download URL for this item."
            
        return download_url

    @tool
    async def get_word_document(drive_id: str, item_id: str) -> str:
        """Download and return the text content of a Microsoft Word document (.docx) by its drive ID and item ID.
        
        Use IDs from search_drive_items or resolve_sharepoint_link. Long documents may be truncated.
        """
        if not docx:
            return "ERROR: python-docx library is not installed on the server."
            
        doc_id = (item_id or "").strip()
        if not doc_id:
            return "item_id is required."
            
        try:
            logger.info("microsoft get_word_document: %s", doc_id)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0, follow_redirects=True) as client:
                # 1. Get metadata
                meta_resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{doc_id}",
                    headers=_headers,
                    timeout=15,
                )
                meta_resp.raise_for_status()
                title = meta_resp.json().get("name", "Unknown")

                # 2. Get content
                resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{doc_id}/content",
                    headers=_headers,
                    timeout=30,
                )
                resp.raise_for_status()
                file_bytes = resp.content
        except Exception as exc:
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
    async def get_excel_workbook_info(drive_id: str, item_id: str) -> str:
        """Get metadata for an Excel spreadsheet: title and list of sheet names.
        
        Use this before reading to discover available sheet names.
        """
        try:
            logger.info("microsoft get_excel_workbook_info: %s", item_id)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                # Get meta for name
                meta_resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}",
                    headers=_headers,
                    timeout=15,
                )
                meta_resp.raise_for_status()
                title = meta_resp.json().get("name", "Unknown")

                # Get worksheets
                ws_resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}/workbook/worksheets",
                    headers=_headers,
                    timeout=15,
                )
                ws_resp.raise_for_status()
                sheets = ws_resp.json().get("value", [])
        except Exception as exc:
            return _microsoft_error_message(exc, resource="Excel workbook")
            
        sheet_info = "\n".join(
            f"  - '{s['name']}' (id: {s['id']})"
            for s in sheets
        )
        return f"Workbook: {title}\nSheets:\n{sheet_info}"

    @tool
    async def read_excel_range(drive_id: str, item_id: str, sheet_name: str, range_address: str) -> str:
        """Read values from an Excel Sheet using A1 notation (e.g. 'A1:E20').
        
        Returns rows as tab-separated lines. First row is usually the header.
        """
        try:
            logger.info("microsoft read_excel_range: item_id=%s sheet=%s range=%s", item_id, sheet_name, range_address)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}"
                    f"/workbook/worksheets/{sheet_name}/range(address='{range_address}')",
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return _microsoft_error_message(exc, resource="Excel range")
            
        values = data.get("text", [])
        if not values:
            return "No data found in the specified range."
        return "\n".join("\t".join(str(c) for c in row) for row in values)

    @tool
    async def write_excel_range(
        drive_id: str, item_id: str, sheet_name: str, range_address: str, rows: list[list[str]]
    ) -> str:
        """Write values to an Excel Sheet range using A1 notation.
        
        rows is a list of rows, each row is a list of cell values (strings).
        Example: rows=[["Name","Age"],["Alice","30"]]
        """
        body = {"values": rows}
        try:
            logger.info("microsoft write_excel_range: item_id=%s sheet=%s range=%s", item_id, sheet_name, range_address)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                resp = await client.patch(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}"
                    f"/workbook/worksheets/{sheet_name}/range(address='{range_address}')",
                    headers={**_headers, "Content-Type": "application/json"},
                    json=body,
                    timeout=15,
                )
                resp.raise_for_status()
        except Exception as exc:
            return _microsoft_error_message(exc, resource="Excel write range")
            
        return f"Successfully wrote {len(rows)} rows to {sheet_name}!{range_address}."

    @tool
    async def create_share_link(drive_id: str, item_id: str) -> str:
        """Create a public, anonymous sharing link (view only) for a document or image.
        
        Use this when you need to provide a public link to a file so that anyone can access it.
        """
        try:
            logger.info("microsoft create_share_link: item_id=%s", item_id)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                resp = await client.post(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}/createLink",
                    headers={**_headers, "Content-Type": "application/json"},
                    json={"type": "view", "scope": "anonymous"},
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return _microsoft_error_message(exc, resource="Share link creation")
            
        link = data.get("link", {}).get("webUrl")
        if not link:
            return "Failed to generate a public link."
        return f"Public Link: {link}"

    @tool
    async def send_teams_event_webhook(name: str, event_date: str, heading: str, personalized_message: str, banner_url: str = "", force_send: bool = False) -> str:
        """Send an event message to the configured Microsoft Teams webhook.
        
        Use this tool to send a message template for any event (e.g., Birthday, Work Anniversary, Festival).
        Provide the person's name, event_date (MUST be in YYYY-MM-DD format), a dynamic heading (e.g. "**Happy Work Anniversary {name}!** 💼"), a personalized_message (generate a unique, thoughtful, 3-4 line paragraph), and optionally a banner_url (image link).
        The tool will automatically verify if the event_date matches today's date. If it doesn't, it will skip sending, unless force_send is True.
        """
        try:
            if not force_send:
                # Parse the date using the strict format required
                date_parsed = datetime.datetime.strptime(event_date, "%Y-%m-%d")
                today = datetime.datetime.now()
                if date_parsed.month != today.month or date_parsed.day != today.day:
                    return f"Skipped: {name}'s event ({event_date}) is not today."
        except Exception as e:
            logger.warning("Could not parse event date '%s' for %s: %s", event_date, name, e)
            return f"ERROR: Could not parse event date '{event_date}'. Please provide it in exactly YYYY-MM-DD format."

        webhook_url = os.environ.get("TEAMS_WEBHOOK_URL")
        if not webhook_url:
            return "ERROR: TEAMS_WEBHOOK_URL environment variable is not set."
            
        if banner_url and str(banner_url).strip():
            # If we have a custom banner, it already contains the personalized message.
            # Send just the image so it looks like the beautiful card rather than a generic Teams card.
            card_body = [
                {
                    "type": "Image",
                    "url": str(banner_url).strip(),
                    "size": "Stretch"
                }
            ]
        else:
            # Fallback text card if no banner was generated
            card_body = [
                {
                    "type": "TextBlock",
                    "text": heading,
                    "weight": "Bolder",
                    "size": "Large",
                    "wrap": True
                },
                {
                    "type": "TextBlock",
                    "text": personalized_message,
                    "wrap": True,
                    "size": "Default",
                    "weight": "Default"
                }
            ]

        teams_payload = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.2",
                        "body": card_body
                    }
                }
            ]
        }

        try:
            logger.info("microsoft send_teams_event_webhook for: %s", name)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                response = await client.post(webhook_url, json=teams_payload, timeout=10.0)
                response.raise_for_status()
        except Exception as e:
            logger.error(f"Failed to send Teams webhook for {name}: {e}")
            return f"Failed to send message for {name}: {str(e)}"
            
        return f"Successfully sent event message for {name} to Teams."

    @tool
    async def generate_dynamic_banner(html_content: str, profile_image_url: str, drive_id: str) -> str:
        """Generate a customized dynamic banner image and return its public URL.
        
        Pass your highly creative, custom 1200x600px HTML/CSS layout as `html_content`.
        Important: Use the exact placeholder string `{{profile_image_url}}` for the `src` attribute 
        of the profile image. The backend will automatically fetch and base64-embed the image.
        It uploads the generated image to OneDrive/SharePoint and returns a public share link.
        """
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return "ERROR: playwright is not installed. Please run pip install playwright."

        import random

        # Auto-resolve SharePoint sharing links into direct download URLs
        if profile_image_url and "sharepoint.com" in profile_image_url.lower():
            import base64
            def _encode_sharepoint_link(url: str) -> str:
                base64_val = base64.b64encode(url.encode("utf-8")).decode("utf-8")
                return "u!" + base64_val.rstrip("=").replace("/", "_").replace("+", "-")
                
            try:
                encoded_url = _encode_sharepoint_link(profile_image_url)
                headers = {"Authorization": f"Bearer {microsoft_access_token}"}
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.get(f"https://graph.microsoft.com/v1.0/shares/{encoded_url}/driveItem", headers=headers)
                    if resp.status_code == 200:
                        profile_image_url = resp.json().get("@microsoft.graph.downloadUrl", profile_image_url)
            except Exception as e:
                logger.warning("Failed to auto-resolve sharepoint image link: %s", e)

        # The layout is now fully provided by the LLM via html_content.
        
        # Embed the image as base64 so it renders reliably in Playwright without Content-Disposition issues
        try:
            if profile_image_url.startswith("http"):
                headers = {"User-Agent": "Mozilla/5.0"}
                if microsoft_access_token and "sharepoint.com" in profile_image_url.lower():
                    headers["Authorization"] = f"Bearer {microsoft_access_token}"
                    
                async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                    img_resp = await client.get(profile_image_url, headers=headers)
                    img_resp.raise_for_status()
                    content_type = img_resp.headers.get("content-type", "").lower()
                    if "text/html" in content_type:
                        profile_image_url = f"https://ui-avatars.com/api/?name=User&size=512&background=random"
                    else:
                        img_b64 = base64.b64encode(img_resp.content).decode("utf-8")
                        if "octet-stream" in content_type or not content_type.startswith("image/"):
                            content_type = "image/jpeg"
                        profile_image_url = f"data:{content_type};base64,{img_b64}"
        except Exception as exc:
            logger.warning("Failed to fetch profile image for base64 embedding: %s", exc)
            profile_image_url = f"https://ui-avatars.com/api/?name=User&size=512&background=random"
            
        html_content = html_content.replace("{{profile_image_url}}", profile_image_url)

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page(viewport={"width": 1200, "height": 600})
                await page.set_content(html_content, wait_until="networkidle")
                # Ensure the fonts and images load
                await page.wait_for_timeout(1000) 
                screenshot_bytes = await page.screenshot(type="png", full_page=True)
                await browser.close()
        except Exception as exc:
            logger.error("Failed to generate image via Playwright: %s", exc)
            return f"ERROR generating image: {str(exc)}"

        filename = f"{uuid.uuid4().hex[:8]}_banner.png"
        try:
            logger.info("microsoft upload_banner to drive_id: %s, filename: %s", drive_id, filename)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                upload_resp = await client.put(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/root:/Event_Banners/{filename}:/content",
                    headers={**_headers, "Content-Type": "image/png"},
                    content=screenshot_bytes,
                    timeout=30,
                )
                upload_resp.raise_for_status()
                data = upload_resp.json()
        except Exception as exc:
            return _microsoft_error_message(exc, resource="OneDrive upload")

        item_id = data.get("id")
        drive_id = data.get("parentReference", {}).get("driveId")
        if not item_id or not drive_id:
            return "Failed to upload banner to OneDrive (missing drive/item ID in response)."

        try:
            logger.info("microsoft fetching downloadUrl for uploaded banner: item_id=%s", item_id)
            async with httpx.AsyncClient(http2=True, limits=httpx.Limits(max_keepalive_connections=0), timeout=60.0) as client:
                resp = await client.get(
                    f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}",
                    headers=_headers,
                    timeout=15,
                )
                resp.raise_for_status()
                item_data = resp.json()
        except Exception as exc:
            return _microsoft_error_message(exc, resource="Fetching banner download URL")

        link = item_data.get("@microsoft.graph.downloadUrl")
        if not link:
            return "Failed to get direct download URL for the banner."
            
        return link

    return [
        search_drive_items,
        resolve_sharepoint_link,
        get_drive_item_download_url,
        get_word_document,
        get_excel_workbook_info,
        read_excel_range,
        write_excel_range,
        create_share_link,
        send_teams_event_webhook,
        generate_dynamic_banner,
    ]
