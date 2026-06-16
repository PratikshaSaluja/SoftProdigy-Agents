"""Client profile CRUD routes."""
from fastapi import APIRouter, Depends, HTTPException, Query

from api.dependencies import get_current_user
from lib.client_models import ClientCreate, ClientUpdate
from lib.client_repo import ClientRepo

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post("", status_code=201)
async def create_client(
    payload: ClientCreate,
    user_id: str = Depends(get_current_user),
) -> dict:
    return await ClientRepo().create(payload, user_id)


@router.get("")
async def list_clients(
    user_id: str = Depends(get_current_user),
    limit: int = Query(10, ge=1, le=50),
    cursor: str | None = Query(None),
) -> dict:
    return await ClientRepo().list_for_user(user_id, limit=limit, cursor=cursor)


@router.get("/{client_id}")
async def get_client(
    client_id: str,
    user_id: str = Depends(get_current_user),
) -> dict:
    client = await ClientRepo().get(client_id, user_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client


@router.patch("/{client_id}")
async def update_client(
    client_id: str,
    payload: ClientUpdate,
    user_id: str = Depends(get_current_user),
) -> dict:
    client = await ClientRepo().update(client_id, payload, user_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client


@router.delete("/{client_id}", status_code=204)
async def delete_client(
    client_id: str,
    user_id: str = Depends(get_current_user),
) -> None:
    ok = await ClientRepo().delete(client_id, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Client not found")
