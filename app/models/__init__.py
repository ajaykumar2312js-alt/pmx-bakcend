from app.models.project_model import ProjectModel
from app.models.issue_model import IssueModel
from app.models.sprint_model import SprintModel
from app.models.backlog_item_model import BacklogItemModel
from app.models.comment_model import CommentModel
from app.models.user_model import UserModel
from app.models.notification_model import NotificationModel
from app.models.audit_log_model import AuditLogModel

ALL_MODELS = [
    ProjectModel,
    IssueModel,
    SprintModel,
    BacklogItemModel,
    CommentModel,
    UserModel,
    NotificationModel,
    AuditLogModel,
]

async def ensure_all_indexes(db) -> None:
    """Called once at application startup to create all collection indexes."""
    for model in ALL_MODELS:
        await model.ensure_indexes(db)
