from fastapi import APIRouter

from dependencies import CurrentUserDep, ReportServiceDep
from schemas.report import ReportOut

# só do admin (403 no service)
router = APIRouter(prefix="/v1/reports", tags=["reports"])


@router.get("", response_model=ReportOut)
def get_report(current_user: CurrentUserDep, reports: ReportServiceDep):
    return reports.summary(current_user)
