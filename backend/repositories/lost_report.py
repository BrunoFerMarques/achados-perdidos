"""Repository for lost-item reports."""

from collections.abc import Sequence

from sqlalchemy import func, select

from domain.lost_reports import LostReportStatus
from models.lost_report import LostReport
from repositories.base import Repository


class LostReportRepository(Repository[LostReport]):
    model = LostReport

    def count_by_location(self) -> dict[int, int]:
        # todos os relatos, em qualquer estado: cada um é uma perda que alguém contou
        stmt = select(LostReport.location_id, func.count()).group_by(LostReport.location_id)
        return dict(self._session.execute(stmt).all())

    def list_active(self, category_id: int | None = None) -> Sequence[LostReport]:
        """Returns active reports, optionally filtered by category (RN30)."""
        stmt = select(LostReport).where(LostReport.status == LostReportStatus.ATIVO)

        if category_id is not None:
            stmt = stmt.where(LostReport.category_id == category_id)

        stmt = stmt.order_by(LostReport.id)

        return self._session.scalars(stmt).all()

    def lock_active(self) -> Sequence[LostReport]:
        """Os relatos ativos, travados até o commit, como os outros prazos (RN33). Quem decide
        quais venceram é o is_expired, em Python, pra não ter duas contas do mesmo prazo."""
        stmt = (
            select(LostReport)
            .where(LostReport.status == LostReportStatus.ATIVO)
            .order_by(LostReport.id)
            .with_for_update()
        )
        return self._session.scalars(stmt.execution_options(populate_existing=True)).all()

    def list_by_user(self, user_id: int) -> Sequence[LostReport]:
        """Lists all reports created by a specific user, newest first."""
        stmt = (
            select(LostReport).where(LostReport.user_id == user_id).order_by(LostReport.id.desc())
        )
        return self._session.scalars(stmt).all()
