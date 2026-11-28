from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from domain.items import IN_CUSTODY_STATUSES, LEFT_POINT_STATUSES, ItemStatus
from domain.permissions import can_view_reports, ensure
from domain.reports import in_days, return_rate
from models import Location, User
from repositories.unit_of_work import UnitOfWork


@dataclass(frozen=True)
class LocationCount:
    location_id: int
    count: int


@dataclass(frozen=True)
class Report:
    lost_by_location: list[LocationCount]
    found_by_location: list[LocationCount]
    in_custody: int
    returned: int
    expired: int
    disposed: int
    left: int  # saíram do ponto: devolvidos, expirados e destinados
    return_rate: float | None
    average_days_to_return: float | None


class ReportService:
    """Os relatórios do admin (scope §13): onde mais se perde e se acha, quanto volta ao dono e
    em quanto tempo. Só lê."""

    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    def summary(self, actor: User) -> Report:
        ensure(can_view_reports(actor))
        statuses = self._uow.items.count_by_status()

        def total(group: Iterable[ItemStatus]) -> int:
            return sum(statuses.get(status, 0) for status in group)

        returned = statuses.get(ItemStatus.RETURNED, 0)
        left = total(LEFT_POINT_STATUSES)
        locations = self._uow.locations.list_all()
        return Report(
            lost_by_location=_ranked(locations, self._uow.lost_reports.count_by_location()),
            found_by_location=_ranked(locations, self._uow.items.count_found_by_location()),
            in_custody=total(IN_CUSTODY_STATUSES),
            returned=returned,
            expired=statuses.get(ItemStatus.EXPIRED, 0),
            disposed=statuses.get(ItemStatus.DISPOSED, 0),
            left=left,
            return_rate=return_rate(returned, left),
            average_days_to_return=in_days(self._uow.custody.average_time_to_return()),
        )


def _ranked(locations: Sequence[Location], counts: dict[int, int]) -> list[LocationCount]:
    """Os locais com pelo menos um, do que tem mais para o que tem menos. A lista vem por nome, e
    o sorted mantém essa ordem no empate."""
    ranked = sorted(
        (location for location in locations if counts.get(location.id)),
        key=lambda location: -counts[location.id],
    )
    return [LocationCount(location.id, counts[location.id]) for location in ranked]
