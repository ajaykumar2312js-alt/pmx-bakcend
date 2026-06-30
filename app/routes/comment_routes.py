from fastapi import APIRouter, Request
from app.validation.schemas import CommentPayload
from app.services import comment_service
from app.utils.response import success_response

router = APIRouter()

VALID_PARENT_TYPES = {"stories", "tasks", "bugs"}


def _extract_user_id(request: Request) -> str | None:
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


@router.get("/{parent_type}/{parent_id}/comments")
async def list_comments(parent_type: str, parent_id: str):
    data = await comment_service.get_comments(parent_id)
    return success_response("Comments retrieved", data=data)


@router.post("/{parent_type}/{parent_id}/comments")
async def add_comment(parent_type: str, parent_id: str, payload: CommentPayload, request: Request):
    author_id = _extract_user_id(request)
    data = await comment_service.add_comment(parent_id, payload.model_dump(), author_id=author_id)

    # Fire notifications (non-blocking — never fail the comment response)
    try:
        from app.database import get_database
        from app.services.notification_service import create_notification
        from bson import ObjectId

        db = get_database()
        issue = await db.issues.find_one(
            {"_id": ObjectId(parent_id)},
            {"assigneeId": 1, "title": 1},
        )
        issue_title = issue.get("title", "an issue") if issue else "an issue"
        assignee_id = str(issue["assigneeId"]) if issue and issue.get("assigneeId") else None
        body_preview = (payload.body or "")[:120]

        # Resolve actor name once for reuse
        actor_name = "Someone"
        if author_id:
            actor = await db.users.find_one(
                {"_id": ObjectId(author_id)}, {"firstName": 1, "lastName": 1}
            )
            if actor:
                actor_name = f"{actor.get('firstName', '')} {actor.get('lastName', '')}".strip()

        # 1. COMMENT notification → issue assignee (if different from author)
        if assignee_id and assignee_id != author_id:
            await create_notification(
                recipient_id=assignee_id,
                notif_type="COMMENT",
                title=f'New comment on "{issue_title}"',
                message=f"{actor_name}: {body_preview}",
                actor_id=author_id,
                related_item_id=parent_id,
                related_item_type=parent_type,
            )

        # 2. MENTION notifications → each mentioned user (skip author + already-notified assignee)
        already_notified = {author_id, assignee_id} - {None}
        mentioned_ids: list = data.get("mentionedUserIds") or []
        for mentioned_id in mentioned_ids:
            if mentioned_id and mentioned_id not in already_notified:
                await create_notification(
                    recipient_id=mentioned_id,
                    notif_type="MENTION",
                    title=f'{actor_name} mentioned you in "{issue_title}"',
                    message=body_preview,
                    actor_id=author_id,
                    related_item_id=parent_id,
                    related_item_type=parent_type,
                )
                already_notified.add(mentioned_id)
    except Exception:
        pass  # Notification failure must never block the comment response

    return success_response("Comment added", data=data, status_code=201)
