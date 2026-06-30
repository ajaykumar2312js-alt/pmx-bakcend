from fastapi import APIRouter
from app.services import dashboard_service
from app.utils.response import success_response, error_response

router = APIRouter()


@router.get("/projects/{project_id}/dashboard")
async def get_dashboard(project_id: str):
    try:
        data = await dashboard_service.get_dashboard_summary(project_id)
        return success_response("Dashboard summary retrieved", data=data)
    except Exception as e:
        return error_response(str(e), status_code=500)
