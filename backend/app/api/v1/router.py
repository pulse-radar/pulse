from fastapi import APIRouter

from app.api.v1.approvals import router as approvals_router
from app.api.v1.attachments import router as attachments_router
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.calendar import router as calendar_router
from app.api.v1.capture import router as capture_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.errors import router as errors_router
from app.api.v1.exports import router as exports_router
from app.api.v1.imports import router as imports_router
from app.api.v1.invitations import router as invitations_router
from app.api.v1.labels import router as labels_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.project_templates import router as project_templates_router
from app.api.v1.projects import router as projects_router
from app.api.v1.push import router as push_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.search import router as search_router
from app.api.v1.teams import router as teams_router
from app.api.v1.users import router as users_router
from app.api.v1.weekly_report import router as weekly_report_router
from app.api.v1.whatsapp import router as whatsapp_router

api_v1_router = APIRouter()
api_v1_router.include_router(auth_router)
api_v1_router.include_router(organizations_router)
api_v1_router.include_router(projects_router)
api_v1_router.include_router(tasks_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(labels_router)
api_v1_router.include_router(teams_router)
api_v1_router.include_router(invitations_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(calendar_router)
api_v1_router.include_router(imports_router)
api_v1_router.include_router(whatsapp_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(project_templates_router)
api_v1_router.include_router(weekly_report_router)
api_v1_router.include_router(search_router)
api_v1_router.include_router(attachments_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(errors_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(push_router)
api_v1_router.include_router(exports_router)
api_v1_router.include_router(capture_router)
