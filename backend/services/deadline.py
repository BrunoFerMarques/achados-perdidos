from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from domain.claims import ClaimStatus
from domain.clock import Clock
from domain.custody import CustodyEvent
from domain.deadlines import (
    CUSTODY_WINDOW,
    DELIVERY_WINDOW,
    is_custody_expired,
    is_delivery_expired,
)
from domain.items import ItemStatus
from domain.lost_reports import (
    LostReportStatus,
    ensure_transition,
    is_expired,
)
from models import Item
from repositories.unit_of_work import UnitOfWork


@dataclass
class DeadlineResult:
    cancelled_items: int = 0
    expired_items: int = 0
    expired_claims: int = 0
    expired_reports: int = 0


class DeadlineService:
    """Processes automatic deadline transitions."""

    def __init__(
        self,
        uow: UnitOfWork,
        clock: Clock,
        on_item_available: Callable[[Item], None] | None = None,
    ):
        self._uow = uow
        self._clock = clock
        self._on_item_available = on_item_available

    def run(self) -> DeadlineResult:
        now = self._clock.now()
        result = DeadlineResult()

        try:
            result.expired_reports = self.expire_reports(now)
            result.cancelled_items = self.cancel_overdue_deliveries(now)

            released_ids = self.expire_reservations(now)
            result.expired_claims = len(released_ids)

            result.expired_items = self.expire_custody(now)

            self._notify_released_items(released_ids)

            return result

        except Exception:
            self._uow.rollback()
            raise

    def cancel_overdue_deliveries(self, now: datetime) -> int:
        """RN03: cancel items not delivered within seven days."""
        count = 0
        cutoff = now - DELIVERY_WINDOW

        item_ids = self._uow.items.list_overdue_delivery_ids(cutoff)

        for item_id in item_ids:
            item = self._uow.items.get_for_update(item_id)

            if (
                item is None
                or item.status != ItemStatus.REGISTERED
                or not is_delivery_expired(item.created_at, now)
            ):
                self._uow.rollback()
                continue

            item.transition_to(
                ItemStatus.CANCELLED,
                by=None,
                at=now,
            )

            self._uow.commit()
            count += 1

        return count

    def expire_custody(self, now: datetime) -> int:
        """RN04: expire items after sixty days in custody."""
        count = 0
        cutoff = now - CUSTODY_WINDOW

        item_ids = self._uow.items.list_overdue_custody_ids(cutoff)

        for item_id in item_ids:
            item = self._uow.items.get_for_update(item_id)

            if item is None or item.status != ItemStatus.AVAILABLE:
                self._uow.rollback()
                continue

            received_at = self._received_at(item)

            if (
                received_at is None
                or not is_custody_expired(received_at, now)
                or self._uow.claims.has_pending_claim(item.id)
            ):
                self._uow.rollback()
                continue

            item.transition_to(
                ItemStatus.EXPIRED,
                by=None,
                at=now,
            )

            self._uow.commit()
            count += 1

        return count

    def expire_reservations(self, now: datetime) -> list[int]:
        """RN44: expire approved claims and release their items."""
        released_ids = []

        claim_ids = self._uow.claims.list_overdue_reservation_ids(now)

        for claim_id in claim_ids:
            claim = self._uow.claims.get_for_update(claim_id)

            if (
                claim is None
                or claim.status != ClaimStatus.APPROVED
                or claim.pickup_deadline is None
                or now < claim.pickup_deadline
            ):
                self._uow.rollback()
                continue

            item = self._uow.items.get_for_update(claim.item_id)

            if item is None or item.status != ItemStatus.RESERVED:
                self._uow.rollback()
                continue

            claim.transition_to(ClaimStatus.EXPIRED)

            item.transition_to(
                ItemStatus.AVAILABLE,
                by=None,
                at=now,
            )

            item_id = item.id

            # The claim, item and custody record are saved together.
            self._uow.commit()
            released_ids.append(item_id)

        return released_ids

    def expire_reports(self, now: datetime) -> int:
        """RN33: expire active reports after sixty days."""
        count = 0

        report_ids = self._uow.lost_reports.list_active_ids()

        for report_id in report_ids:
            report = self._uow.lost_reports.get_for_update(report_id)

            if (
                report is None
                or report.status != LostReportStatus.ATIVO
                or not is_expired(report.created_at, now)
            ):
                self._uow.rollback()
                continue

            ensure_transition(
                LostReportStatus(report.status),
                LostReportStatus.EXPIRADO,
            )

            report.status = LostReportStatus.EXPIRADO

            self._uow.commit()
            count += 1

        return count

    def _notify_released_items(self, item_ids: list[int]) -> None:
        """RN30: run matching after the release has been committed."""
        if self._on_item_available is None:
            return

        for item_id in item_ids:
            item = self._uow.items.get(item_id)

            if item is not None and item.status == ItemStatus.AVAILABLE:
                self._on_item_available(item)

    @staticmethod
    def _received_at(item: Item) -> datetime | None:
        return min(
            (record.at for record in item.history if record.event == CustodyEvent.RECEIPT),
            default=None,
        )
