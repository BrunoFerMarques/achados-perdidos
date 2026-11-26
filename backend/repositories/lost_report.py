"""Repository for lost-item reports."""

from collections.abc import Sequence

from sqlalchemy import select

from domain.lost_reports import LostReportStatus
from models.lost_report import LostReport
from repositories.base import Repository


class LostReportRepository(Repository[LostReport]):
    model = LostReport

    def list_active(self, category_id: int | None = None) -> Sequence[LostReport]:
        """Returns active reports, optionally filtered by category (RN30)."""
        stmt = select(LostReport).where(LostReport.status == LostReportStatus.ATIVO)

        if category_id is not None:
            stmt = stmt.where(LostReport.category_id == category_id)

        stmt = stmt.order_by(LostReport.id)

        return self._session.scalars(stmt).all()

    def list_by_user(self, user_id: int) -> Sequence[LostReport]:
        """Lists all reports created by a specific user, newest first."""
        stmt = (
            select(LostReport).where(LostReport.user_id == user_id).order_by(LostReport.id.desc())
        )
        return self._session.scalars(stmt).all()

    def get_for_update(self, report_id: int) -> LostReport | None:
        stmt = select(LostReport).where(LostReport.id == report_id).with_for_update()

        return self._session.scalars(stmt.execution_options(populate_existing=True)).one_or_none()

    def list_active_ids(self) -> Sequence[int]:
        stmt = (
            select(LostReport.id)
            .where(LostReport.status == LostReportStatus.ATIVO)
            .order_by(LostReport.id)
        )

        return self._session.scalars(stmt).all()
