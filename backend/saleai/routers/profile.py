from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from saleai.schemas.shop import UUID_PATTERN, Profile
from saleai.services import profiles
from saleai.services.auth import optional_identity
from saleai.services.ratelimit import rate_limit


def prevent_profile_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/shop/profile", dependencies=[Depends(rate_limit), Depends(prevent_profile_cache)])


def require_guest(request: Request, *, mutation: bool = False) -> None:
    if optional_identity(request, mutation=mutation) is not None:
        raise HTTPException(403, "Bạn đã đăng nhập. Hãy sử dụng hồ sơ tài khoản.")


@router.get("", response_model=Profile)
def get(request: Request, anon_id: str = Query(pattern=UUID_PATTERN)) -> Profile:
    require_guest(request)
    profile = profiles.get(request.app.state.engine, anon_id)
    if profile is None:
        raise HTTPException(404, "Chưa có hồ sơ đã lưu.")
    return profile


@router.put("", response_model=Profile)
def put(body: Profile, request: Request) -> Profile:
    require_guest(request, mutation=True)
    return profiles.put(request.app.state.engine, body)


@router.delete("")
def delete(request: Request, anon_id: str = Query(min_length=1, max_length=64)) -> dict[str, bool]:
    require_guest(request, mutation=True)
    profiles.delete(request.app.state.engine, anon_id)
    request.app.state.shop.forget(anon_id)
    return {"deleted": True}
