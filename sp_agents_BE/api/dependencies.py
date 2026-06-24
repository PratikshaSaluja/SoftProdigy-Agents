from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from lib.keycloak_auth import verify_access_token

_bearer = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    """Verify a Keycloak access token and return the user's sub (user id)."""
    try:
        claims = await verify_access_token(credentials.credentials)
        return str(claims["sub"])
    except Exception as exc:
        print(f"Auth error: {exc}")
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
        ) from exc
