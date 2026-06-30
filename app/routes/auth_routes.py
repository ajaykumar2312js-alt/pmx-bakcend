from fastapi import APIRouter, Request, Response
from app.services import auth_service
from app.validation.schemas import LoginPayload
from app.utils.response import success_response, error_response

router = APIRouter()

_REFRESH_COOKIE = "pmx_refresh"
_REFRESH_PATH   = "/api/v1/auth/refresh"
_COOKIE_MAX_AGE = 7 * 24 * 60 * 60   # 7 days in seconds


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=_REFRESH_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,          # flip to True behind HTTPS in production
        max_age=_COOKIE_MAX_AGE,
        path=_REFRESH_PATH,
    )


# ─── Login ────────────────────────────────────────────────────────────────────

@router.post("/auth/login")
async def login(payload: LoginPayload, response: Response):
    try:
        user = await auth_service.authenticate_user(payload.email, payload.password)
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_CREDENTIALS", "message": str(e)}], status_code=401)

    user_id = str(user["_id"])
    access_token  = auth_service.create_access_token(user_id)
    refresh_token = auth_service.create_refresh_token(user_id)
    _set_refresh_cookie(response, refresh_token)

    return success_response("Login successful", data={
        "token":     access_token,
        "expiresIn": 3600,
    })


# ─── Current User ─────────────────────────────────────────────────────────────

@router.get("/auth/me")
async def get_me(request: Request):
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return error_response("Unauthorized", status_code=401)

    token = auth_header.split(" ", 1)[1]
    try:
        user = await auth_service.get_user_from_token(token)
    except ValueError as e:
        return error_response(str(e), [{"code": "UNAUTHORIZED", "message": str(e)}], status_code=401)

    return success_response("User retrieved", data=auth_service.format_me_response(user))


# ─── Refresh ──────────────────────────────────────────────────────────────────

@router.post("/auth/refresh")
async def refresh(request: Request, response: Response):
    refresh_token = request.cookies.get(_REFRESH_COOKIE)
    if not refresh_token:
        return error_response("No refresh token", [{"code": "NO_REFRESH_TOKEN"}], status_code=401)

    try:
        payload = auth_service.decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise ValueError("Invalid token type")
        user_id = payload["sub"]
    except ValueError as e:
        return error_response(str(e), [{"code": "INVALID_REFRESH_TOKEN", "message": str(e)}], status_code=401)

    new_access  = auth_service.create_access_token(user_id)
    new_refresh = auth_service.create_refresh_token(user_id)
    _set_refresh_cookie(response, new_refresh)

    return success_response("Token refreshed", data={
        "token":     new_access,
        "expiresIn": 3600,
    })


# ─── Logout ───────────────────────────────────────────────────────────────────

@router.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie(_REFRESH_COOKIE, path=_REFRESH_PATH)
    return success_response("Logged out")
