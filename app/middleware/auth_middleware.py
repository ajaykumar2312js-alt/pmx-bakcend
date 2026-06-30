from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from app.utils.current_user import set_current_user_id
from app.services.auth_service import decode_token

class CurrentUserMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]
            try:
                payload = decode_token(token)
                if payload.get("type") == "access":
                    set_current_user_id(payload.get("sub"))
            except Exception:
                # Silently ignore invalid tokens in middleware; routes will validate via dependencies
                pass
        
        response = await call_next(request)
        return response
