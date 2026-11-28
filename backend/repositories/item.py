from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import or_, select

from domain.custody import CustodyEvent
from domain.items import DOCUMENTS_CATEGORY, PUBLIC_STATUSES, ItemStatus
from models import Category, CustodyRecord, Item
from repositories.base import Repository


class ItemRepository(Repository[Item]):
    model = Item

    def get_for_update(self, item_id: int) -> Item | None:
        # locks the row until the commit: two attendants receiving the same item at once run one
        # after the other, and the second one sees the status the first one left (409)
        stmt = select(Item).where(Item.id == item_id).with_for_update()
        return self._session.scalars(stmt.execution_options(populate_existing=True)).one_or_none()

    def list_registered(self) -> Sequence[Item]:
        """Items no counter has received yet, oldest first, from every point: the finder may hand
        an item in anywhere (RN02)."""
        stmt = select(Item).where(Item.status == ItemStatus.REGISTERED).order_by(Item.id)
        return self._session.scalars(stmt).all()

    def list_in_triage(self, point_ids: set[int] | None, *, not_found_by: int) -> Sequence[Item]:
        """Itens recebidos esperando as perguntas, dos mais antigos aos mais novos. `point_ids`
        filtra os que estão nesses pontos (None = todos). Os achados por `not_found_by` ficam de
        fora, porque ele não pode escrever as perguntas deles (RN20)."""
        stmt = (
            select(Item)
            .where(Item.status == ItemStatus.IN_TRIAGE)
            # finder_id NULL (conta apagada) também entra: no SQL, NULL <> 5 não é verdadeiro
            .where(or_(Item.finder_id.is_(None), Item.finder_id != not_found_by))
            .order_by(Item.id)
        )
        if point_ids is not None:
            stmt = stmt.where(Item.collection_point_id.in_(point_ids))
        return self._session.scalars(stmt).all()

    def list_by_finder(self, finder_id: int) -> Sequence[Item]:
        """Everything this person registered, newest first."""
        stmt = select(Item).where(Item.finder_id == finder_id).order_by(Item.id.desc())
        return self._session.scalars(stmt).all()

    def list_in_transfer(self, point_ids: set[int] | None) -> Sequence[Item]:
        """Itens em transferência, por ordem de registro. `point_ids` filtra os que saem ou
        chegam nesses pontos (None = todos)."""
        stmt = select(Item).where(Item.status == ItemStatus.IN_TRANSFER).order_by(Item.id)
        if point_ids is not None:
            stmt = stmt.where(
                or_(Item.collection_point_id.in_(point_ids), Item.transfer_to_id.in_(point_ids))
            )
        return self._session.scalars(stmt).all()

    def search_public(
        self,
        *,
        q: str | None,
        category_id: int | None,
        location_id: int | None,
        found_from: date | None,
        found_to: date | None,
    ) -> Sequence[Item]:
        # RN50: only what is on a shelf or on its way; the status never comes from the request
        stmt = select(Item).where(Item.status.in_(PUBLIC_STATUSES))
        if category_id is not None:
            stmt = stmt.where(Item.category_id == category_id)
        if location_id is not None:
            stmt = stmt.where(Item.location_id == location_id)
        if found_from is not None:
            stmt = stmt.where(Item.found_date >= found_from)
        if found_to is not None:
            stmt = stmt.where(Item.found_date <= found_to)
        if q:
            # RN52: the search skips documents, or finding one would confirm the name in it
            stmt = stmt.join(Item.category).where(
                Category.name != DOCUMENTS_CATEGORY,
                Item.description.ilike(f"%{q}%"),
            )
        # newest first; the id breaks ties between items found on the same day
        stmt = stmt.order_by(Item.found_date.desc(), Item.id.desc())
        return self._session.scalars(stmt).all()

    def list_available(self, category_id: int | None = None) -> Sequence[Item]:
        stmt = select(Item).where(Item.status == ItemStatus.AVAILABLE)

        if category_id is not None:
            stmt = stmt.where(Item.category_id == category_id)

        stmt = stmt.order_by(Item.id)

        return self._session.scalars(stmt).all()

    def list_overdue_delivery_ids(self, cutoff: datetime) -> Sequence[int]:
        """RN03: registered items whose delivery deadline has passed."""
        stmt = (
            select(Item.id)
            .where(
                Item.status == ItemStatus.REGISTERED,
                Item.created_at <= cutoff,
            )
            .order_by(Item.id)
        )

        return self._session.scalars(stmt).all()

    def list_overdue_custody_ids(self, cutoff: datetime) -> Sequence[int]:
        """RN04: available items received at least 60 days ago."""
        stmt = (
            select(Item.id)
            .where(
                Item.status == ItemStatus.AVAILABLE,
                Item.history.any(
                    (CustodyRecord.event == CustodyEvent.RECEIPT) & (CustodyRecord.at <= cutoff)
                ),
            )
            .order_by(Item.id)
        )

        return self._session.scalars(stmt).all()
