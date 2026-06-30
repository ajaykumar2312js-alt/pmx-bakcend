from fastapi import FastAPI
from contextlib import asynccontextmanager
from app.database import connect_to_mongo, close_mongo_connection
from fastapi.middleware.cors import CORSMiddleware
from app.middleware.auth_middleware import CurrentUserMiddleware
import uvicorn

@asynccontextmanager
async def lifespan(app: FastAPI):
    connect_to_mongo()
    from app.database import get_database
    from app.models import ensure_all_indexes
    await ensure_all_indexes(get_database())
    yield
    close_mongo_connection()

app = FastAPI(title="PMX API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(CurrentUserMiddleware)

@app.get("/health")
async def health_check():
    return {"status": "ok"}

from app.routes.auth_routes import router as auth_router
from app.routes.project_routes import router as project_router
from app.routes.sprint_routes import router as sprint_router
from app.routes.backlog_routes import router as backlog_router
from app.routes.issue_routes import router as issue_router
from app.routes.epic_routes import router as epic_router
from app.routes.comment_routes import router as comment_router
from app.routes.user_routes import router as user_router
from app.routes.dashboard_routes import router as dashboard_router
from app.routes.notification_routes import router as notification_router
from app.routes.audit_log_routes import router as audit_log_router

app.include_router(auth_router, prefix="/api/v1")
app.include_router(project_router, prefix="/api/v1")
app.include_router(sprint_router, prefix="/api/v1")
app.include_router(backlog_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
# Epic router must come before issue_router to avoid route conflicts on /{parent_type}/...
app.include_router(epic_router, prefix="/api/v1")
app.include_router(issue_router, prefix="/api/v1")
app.include_router(comment_router, prefix="/api/v1")
app.include_router(notification_router, prefix="/api/v1")
app.include_router(user_router, prefix="/api/v1")
app.include_router(audit_log_router, prefix="/api/v1")

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
