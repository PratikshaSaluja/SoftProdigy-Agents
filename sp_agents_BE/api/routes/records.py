import os
import base64
import logging
import httpx
from fastapi import APIRouter, HTTPException, Form, File, UploadFile
from lib.microsoft_auth import get_microsoft_access_token

router = APIRouter(prefix="/records", tags=["Records"])
logger = logging.getLogger(__name__)

def _encode_sharepoint_link(url: str) -> str:
    encoded_b64 = base64.b64encode(url.encode("utf-8")).decode("utf-8")
    return "u!" + encoded_b64.rstrip("=").replace("/", "_").replace("+", "-")

@router.post("")
async def create_record(
    name: str = Form(...),
    date: str = Form(...),
    event: str = Form(...),
    banner: UploadFile | None = File(None)
):
    excel_link = os.environ.get("EXCEL_FILE_LINK")
    if not excel_link:
        excel_link = os.environ.get("EXCEL_LINK")
    if not excel_link:
        raise HTTPException(status_code=500, detail="EXCEL_FILE_LINK environment variable is not set")

    access_token = await get_microsoft_access_token()
    if not access_token:
        raise HTTPException(status_code=500, detail="Microsoft OAuth credentials missing or failed to fetch access token")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    async with httpx.AsyncClient(http2=True, timeout=60.0) as client:
        # 1. Resolve link to driveItem
        encoded_url = _encode_sharepoint_link(excel_link)
        try:
            api_url = f"https://graph.microsoft.com/v1.0/shares/{encoded_url}/driveItem"
            resp = await client.get(api_url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            item_id = data["id"]
            drive_id = data["parentReference"]["driveId"]
        except httpx.HTTPStatusError as e:
            logger.error(f"Failed to resolve Excel link (HTTP {e.response.status_code}): {e.response.text}")
            if e.response.status_code == 401:
                detail = "Microsoft access token is expired or invalid. Please refresh the MICROSOFT_ACCESS_TOKEN in .env."
            else:
                detail = f"Could not resolve the provided Excel link. Graph API Error: {e.response.status_code} {e.response.text}"
            raise HTTPException(status_code=400, detail=detail)
        except Exception as e:
            logger.error(f"Failed to resolve Excel link: {e}")
            raise HTTPException(status_code=400, detail="Could not resolve the provided Excel link. Ensure it is a valid SharePoint sharing link.")

        final_banner_url = ""
        # 1.5. If banner is provided, upload it and get link
        if banner and banner.filename:
            try:
                file_bytes = await banner.read()
                upload_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/root:/Banners/{banner.filename}:/content"
                up_resp = await client.put(
                    upload_url,
                    headers={**headers, "Content-Type": banner.content_type or "application/octet-stream"},
                    content=file_bytes
                )
                up_resp.raise_for_status()
                up_data = up_resp.json()
                banner_item_id = up_data["id"]
                
                # Create public link
                link_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{banner_item_id}/createLink"
                link_resp = await client.post(
                    link_url,
                    headers={**headers, "Content-Type": "application/json"},
                    json={"type": "view", "scope": "anonymous"}
                )
                link_resp.raise_for_status()
                link_data = link_resp.json()
                final_banner_url = link_data.get("link", {}).get("webUrl", "")
            except Exception as e:
                logger.error(f"Failed to upload banner or create link: {e}")
                raise HTTPException(status_code=500, detail="Failed to upload banner image and generate sharing link.")

        # 2. Get the first worksheet
        try:
            ws_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}/workbook/worksheets"
            ws_resp = await client.get(ws_url, headers=headers)
            ws_resp.raise_for_status()
            sheets = ws_resp.json().get("value", [])
            if not sheets:
                raise HTTPException(status_code=400, detail="No worksheets found in the Excel file.")
            
            sheet_id = sheets[0]["id"]
            sheet_name = sheets[0]["name"]
        except Exception as e:
            logger.error(f"Failed to get worksheets: {e}")
            raise HTTPException(status_code=500, detail="Failed to read Excel worksheets.")
        
        # 3. Find the used range to know where to append
        try:
            used_range_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}/workbook/worksheets/{sheet_id}/usedRange"
            ur_resp = await client.get(used_range_url, headers=headers)
            ur_resp.raise_for_status()
            ur_data = ur_resp.json()
            
            row_count = ur_data.get("rowCount", 0)
            text_values = ur_data.get("text", [])
            row_index = ur_data.get("rowIndex", 0) # 0-indexed
            
            # If the sheet is completely empty
            if row_count == 1 and all(not c for c in text_values[0]):
                next_row = 1
            else:
                next_row = row_index + row_count + 1 # 1-indexed for Excel
                
        except Exception as e:
            logger.error(f"Failed to get used range: {e}")
            raise HTTPException(status_code=500, detail="Failed to determine where to append in Excel.")
            
        # 4. Write the new row
        try:
            row_data = [[name, date, event, final_banner_url]]
            write_url = f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}/workbook/worksheets/{sheet_id}/range(address='A{next_row}:D{next_row}')"
            
            patch_resp = await client.patch(
                write_url,
                headers={**headers, "Content-Type": "application/json"},
                json={"values": row_data}
            )
            patch_resp.raise_for_status()
        except Exception as e:
            logger.error(f"Failed to append row: {e}")
            raise HTTPException(status_code=500, detail="Failed to write record to Excel.")
            
    return {"status": "success", "message": "Record pushed to Excel successfully."}
