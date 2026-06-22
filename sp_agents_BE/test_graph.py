import os
import base64
import asyncio
import httpx
from dotenv import load_dotenv

load_dotenv()

def _encode_sharepoint_link(url: str) -> str:
    # Strip quotes if any
    url = url.strip('"\'')
    encoded_b64 = base64.b64encode(url.encode("utf-8")).decode("utf-8")
    return "u!" + encoded_b64.rstrip("=").replace("/", "_").replace("+", "-")

async def test():
    excel_link = os.environ.get("EXCEL_FILE_LINK")
    access_token = os.environ.get("MICROSOFT_ACCESS_TOKEN")
    
    print("Link:", excel_link)
    
    headers = {"Authorization": f"Bearer {access_token}"}
    encoded_url = _encode_sharepoint_link(excel_link)
    print("Encoded URL:", encoded_url)
    
    async with httpx.AsyncClient(http2=True, timeout=60.0) as client:
        api_url = f"https://graph.microsoft.com/v1.0/shares/{encoded_url}/driveItem"
        print("API URL:", api_url)
        resp = await client.get(api_url, headers=headers)
        print("Status:", resp.status_code)
        print("Body:", resp.text)

if __name__ == "__main__":
    asyncio.run(test())
