from fastapi import APIRouter, HTTPException, Query, Request

from saleai.schemas.shop import UUID_PATTERN, Profile
from saleai.services import profiles

router = APIRouter(prefix="/shop/profile")


@router.get("", response_model=Profile)
def get(request: Request, anon_id: str = Query(pattern=UUID_PATTERN)) -> Profile:
    profile = profiles.get(request.app.state.engine, anon_id)
    if profile is None:
        raise HTTPException(404, "Chưa có hồ sơ đã lưu.")
    return profile


@router.put("", response_model=Profile)
def put(body: Profile, request: Request) -> Profile:
    return profiles.put(request.app.state.engine, body)


@router.delete("")
def delete(request: Request, anon_id: str = Query(pattern=UUID_PATTERN)) -> dict[str, bool]:
    profiles.delete(request.app.state.engine, anon_id)
    request.app.state.shop.forget(anon_id)
    return {"deleted": True}
