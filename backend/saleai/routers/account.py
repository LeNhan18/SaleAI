from fastapi import APIRouter, Query, Request, Response

from saleai.schemas.account import (
    AccountProfile,
    AccountProfileInput,
    BalanceInput,
    BalanceView,
    DeleteAccount,
    Deleted,
    PurchaseHistoryItem,
    PurchaseHistoryPage,
    PurchaseUpdate,
    SearchHistoryPage,
)
from saleai.services import auth

router = APIRouter(prefix="/account", tags=["account"])


@router.get("/profile", response_model=AccountProfile)
def get_profile(request: Request) -> AccountProfile:
    owner = auth.require_identity(request)
    return request.app.state.accounts.get_profile(owner.user_id)


@router.put("/profile", response_model=AccountProfile)
def put_profile(body: AccountProfileInput, request: Request) -> AccountProfile:
    owner = auth.require_identity(request, mutation=True)
    result = request.app.state.accounts.put_profile(owner.user_id, body)
    auth.forget_account(request, owner.user_id)
    return result


@router.delete("/profile", response_model=Deleted)
def delete_profile(request: Request) -> Deleted:
    owner = auth.require_identity(request, mutation=True)
    request.app.state.accounts.delete_profile(owner.user_id)
    auth.forget_account(request, owner.user_id)
    return Deleted()


@router.get("/balance", response_model=BalanceView)
def get_balance(request: Request) -> BalanceView:
    owner = auth.require_identity(request)
    return request.app.state.accounts.get_balance(owner.user_id)


@router.put("/balance", response_model=BalanceView)
def put_balance(body: BalanceInput, request: Request) -> BalanceView:
    owner = auth.require_identity(request, mutation=True)
    return request.app.state.accounts.put_balance(owner.user_id, body.balance_vnd)


@router.get("/search-history", response_model=SearchHistoryPage)
def search_history(request: Request, limit: int = Query(20, ge=1, le=50),
                   cursor: str | None = Query(None, max_length=1024)) -> SearchHistoryPage:
    owner = auth.require_identity(request)
    return request.app.state.accounts.search_history(owner.user_id, limit, cursor)


@router.delete("/search-history", response_model=Deleted)
def delete_search_history(request: Request) -> Deleted:
    owner = auth.require_identity(request, mutation=True)
    request.app.state.accounts.delete_search_history(owner.user_id)
    return Deleted()


@router.get("/purchases", response_model=PurchaseHistoryPage)
def purchases(request: Request, limit: int = Query(20, ge=1, le=50),
              cursor: str | None = Query(None, max_length=1024)) -> PurchaseHistoryPage:
    owner = auth.require_identity(request)
    return request.app.state.accounts.purchases(owner.user_id, limit, cursor)


@router.patch("/purchases/{identifier}", response_model=PurchaseHistoryItem)
def update_purchase(identifier: str, body: PurchaseUpdate, request: Request) -> PurchaseHistoryItem:
    owner = auth.require_identity(request, mutation=True)
    return request.app.state.accounts.update_purchase(owner.user_id, identifier, body)


@router.delete("/purchases/{identifier}", response_model=Deleted)
def delete_purchase(identifier: str, request: Request) -> Deleted:
    owner = auth.require_identity(request, mutation=True)
    request.app.state.accounts.delete_purchase(owner.user_id, identifier)
    return Deleted()


@router.delete("", response_model=Deleted)
def delete_account(body: DeleteAccount, request: Request, response: Response) -> Deleted:
    owner = auth.require_identity(request, mutation=True)
    service = request.app.state.accounts
    service.delete_account(owner.user_id, body.password, auth.client_ip(request))
    auth.forget_account(request, owner.user_id)
    auth.clear_cookie(response, service)
    return Deleted()
