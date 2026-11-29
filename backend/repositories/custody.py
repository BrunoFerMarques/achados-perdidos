from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased, selectinload

from domain.custody import CustodyEvent
from models import CustodyRecord


class CustodyRepository:
    """The custody history (RN43): lines are only added. It doesn't inherit Repository on
    purpose, because that would bring delete along."""

    def __init__(self, session: Session):
        self._session = session

    def add(self, record: CustodyRecord) -> None:
        self._session.add(record)

    def average_time_to_return(self) -> timedelta | None:
        """Média do recebimento no balcão até a devolução ao dono, só dos itens devolvidos. None
        se nenhum foi devolvido."""
        received = aliased(CustodyRecord)
        returned = aliased(CustodyRecord)
        stmt = (
            select(func.avg(returned.at - received.at))
            .select_from(returned)
            .join(
                received,
                (received.item_id == returned.item_id) & (received.event == CustodyEvent.RECEIPT),
            )
            .where(returned.event == CustodyEvent.RETURN)
        )
        return self._session.scalar(stmt)

    def list_by_item(self, item_id: int) -> Sequence[CustodyRecord]:
        # oldest first: the history is read in the order it happened. The people come along in
        # one query, or each line would ask for its own
        stmt = (
            select(CustodyRecord)
            .where(CustodyRecord.item_id == item_id)
            .options(selectinload(CustodyRecord.actor))
            .order_by(CustodyRecord.id)
        )
        return self._session.scalars(stmt).all()
