from fastapi import APIRouter, HTTPException, Request
from app.services import notification_service
from app.utils.response import success_response

router = APIRouter(tags=["notifications"])


def _user_id_from_request(request: Request) -> str | None:
    """Return user ID from Bearer token, or None in bypass/unauthenticated mode."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[len("Bearer "):].strip()
    try:
        from app.services.auth_service import decode_token
        payload = decode_token(token)
        return payload.get("sub")
    except Exception:
        return None


@router.get("/notifications")
async def list_notifications(request: Request):
    user_id = _user_id_from_request(request)
    data = await notification_service.list_for_user(user_id)
    return success_response("Notifications retrieved", data=data)


# read-all MUST come before /{notif_id}/read so FastAPI doesn't swallow "read-all" as an ID
@router.patch("/notifications/read-all")
async def mark_all_read(request: Request):
    user_id = _user_id_from_request(request)
    count = await notification_service.mark_all_read(user_id)
    return success_response(f"Marked {count} notifications as read")


@router.patch("/notifications/{notif_id}/read")
async def mark_one_read(notif_id: str, request: Request):
    user_id = _user_id_from_request(request)
    data = await notification_service.mark_read(notif_id, user_id)
    if not data:
        raise HTTPException(status_code=404, detail="Notification not found")
    return success_response("Marked as read", data=data)
