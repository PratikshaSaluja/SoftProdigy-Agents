import os
import time
import httpx
import logging
from fastapi import HTTPException

logger = logging.getLogger(__name__)

# Global cache for the access token
_TOKEN_CACHE = {
    "access_token": None,
    "expires_at": 0
}

async def get_microsoft_access_token() -> str | None:
    """
    Fetch an App-Only access token using the Client Credentials Flow.
    Caches the token in memory until it expires (usually 3600 seconds).
    If no Client ID is present, it falls back to checking MICROSOFT_ACCESS_TOKEN from .env.
    """
    client_id = os.environ.get("MICROSOFT_CLIENT_ID")
    client_secret = os.environ.get("MICROSOFT_CLIENT_SECRET")
    tenant_id = os.environ.get("MICROSOFT_TENANT_ID")
    
    # If OAuth variables are missing, fallback to the direct token (legacy behavior)
    if not client_id or not client_secret or not tenant_id:
        return os.environ.get("MICROSOFT_ACCESS_TOKEN")

    now = time.time()
    # Check if we have a valid cached token (buffer of 60 seconds)
    if _TOKEN_CACHE["access_token"] and _TOKEN_CACHE["expires_at"] > now + 60:
        return _TOKEN_CACHE["access_token"]

    token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    
    data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": "https://graph.microsoft.com/.default",
        "grant_type": "client_credentials"
    }
    
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(token_url, data=data, timeout=10.0)
            resp.raise_for_status()
            token_data = resp.json()
            
            access_token = token_data.get("access_token")
            expires_in = token_data.get("expires_in", 3599)
            
            if access_token:
                _TOKEN_CACHE["access_token"] = access_token
                _TOKEN_CACHE["expires_at"] = now + int(expires_in)
                return access_token
            else:
                logger.error("No access_token found in Microsoft OAuth response.")
                return None
    except httpx.HTTPStatusError as e:
        logger.error(f"Failed to fetch Microsoft access token: {e.response.status_code} {e.response.text}")
        raise HTTPException(status_code=500, detail="Failed to authenticate with Microsoft Graph API.")
    except Exception as e:
        logger.error(f"Error connecting to Microsoft OAuth endpoint: {e}")
        raise HTTPException(status_code=500, detail="Error connecting to Microsoft Graph API.")
