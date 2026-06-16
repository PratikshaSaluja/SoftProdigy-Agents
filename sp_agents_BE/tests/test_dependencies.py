import pytest
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from api.dependencies import get_current_user


@pytest.mark.asyncio
async def test_get_current_user_valid_token():
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="valid-token")
    with patch(
        "api.dependencies.verify_access_token",
        return_value={"sub": "user-123"},
    ):
        uid = await get_current_user(creds)
    assert uid == "user-123"


@pytest.mark.asyncio
async def test_get_current_user_invalid_token_raises_401():
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="bad-token")
    with patch("api.dependencies.verify_access_token", side_effect=ValueError("invalid")):
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(creds)
    assert exc_info.value.status_code == 401
    assert "Invalid or expired token" in exc_info.value.detail
