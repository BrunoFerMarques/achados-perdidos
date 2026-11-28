from dataclasses import dataclass

from domain.items import ItemStatus
from domain.permissions import can_view_reports, ensure
from domain.reports import IN_CUSTODY, in_days, return_rate
from models import User
from repositories.unit_of_work import UnitOfWork


@dataclass(frozen=True)
class LocationCount:
    location_id: int
    lost_reports: int
    found_items: int


@dataclass(frozen=True)
class Report:
    # todos os locais, os com mais perdas primeiro (os sem nenhuma também, com zero)
    locations: list[LocationCount]
    in_custody: int
    returned: int
    expired: int
    disposed: int
    return_rate: float | None
    average_days_to_return: float | None


class ReportService:
    """Os relatórios do admin (scope §13): onde mais se perde, quanto volta ao dono e em quanto
    tempo. Só lê."""

    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    def summary(self, actor: User) -> Report:
        ensure(can_view_reports(actor))
        statuses = self._uow.items.count_by_status()
        returned = statuses.get(ItemStatus.RETURNED, 0)
        expired = statuses.get(ItemStatus.EXPIRED, 0)
        disposed = statuses.get(ItemStatus.DISPOSED, 0)
        return Report(
            locations=self._locations(),
            in_custody=sum(statuses.get(status, 0) for status in IN_CUSTODY),
            returned=returned,
            expired=expired,
            disposed=disposed,
            return_rate=return_rate(returned, expired, disposed),
            average_days_to_return=in_days(self._uow.custody.average_time_to_return()),
        )

    def _locations(self) -> list[LocationCount]:
        lost = self._uow.lost_reports.count_by_location()
        found = self._uow.items.count_found_by_location()
        locations = sorted(
            self._uow.locations.list_all(),
            key=lambda location: (-lost.get(location.id, 0), -found.get(location.id, 0)),
        )
        # a lista já vem por nome, e o sorted mantém essa ordem no empate
        return [
            LocationCount(location.id, lost.get(location.id, 0), found.get(location.id, 0))
            for location in locations
        ]
