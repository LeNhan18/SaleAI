from fastapi import APIRouter, Request, Response

from saleai.schemas.account import Credentials, SessionView
from saleai.services import auth

router = APIRouter(prefix="/auth", tags=["account"])


@router.post("/register", response_model=SessionView, status_code=201)
def register(body: Credentials, request: Request, response: Response) -> SessionView:
    auth.check_login_request(request)
    service = request.app.state.accounts
    view, token = service.register(body.username, body.password, auth.client_ip(request),
                                   prior_token=request.cookies.get(service.cookie_name))
    auth.set_cookie(response, service, token)
    return view


@router.post("/login", response_model=SessionView)
def login(body: Credentials, request: Request, response: Response) -> SessionView:
    auth.check_login_request(request)
    service = request.app.state.accounts
    view, token = service.login(body.username, body.password, auth.client_ip(request),
                                prior_token=request.cookies.get(service.cookie_name))
    auth.set_cookie(response, service, token)
    return view


@router.get("/me", response_model=SessionView)
def me(request: Request, response: Response) -> SessionView:
    service = request.app.state.accounts
    raw = request.cookies.get(service.cookie_name)
    identity = service.resolve_session(raw) if raw is not None else None
    response.headers["Cache-Control"] = "no-store"
    if identity is None:
        if raw is not None:
            auth.clear_cookie(response, service)
        return SessionView()
    return service.session_view(identity)


@router.post("/logout", response_model=SessionView)
def logout(request: Request, response: Response) -> SessionView:
    auth.check_origin(request)
    identity = auth.optional_identity(request, mutation=True)
    service = request.app.state.accounts
    if identity is not None:
        service.revoke(identity)
        auth.forget_account(request, identity.user_id)
    auth.clear_cookie(response, service)
    return SessionView()
