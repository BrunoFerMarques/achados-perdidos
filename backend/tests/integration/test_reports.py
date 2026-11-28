from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from domain.custody import CustodyEvent
from domain.items import ItemStatus
from domain.lost_reports import LostReportStatus
from models import CustodyRecord, Item, Location
from models.lost_report import LostReport

RECEIVED = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def two_locations(db) -> tuple[int, int]:
    first, second = db.scalars(select(Location.id).order_by(Location.id).limit(2))
    return first, second


@pytest.fixture
def add_item(db, refs, origin):
    def add(status: ItemStatus, location_id: int | None = None) -> Item:
        category_id, default_location, color_id = refs
        item = Item(
            category_id=category_id,
            location_id=location_id or default_location,
            color_id=color_id,
            collection_point_id=origin.id,
            description="Garrafa azul",
            found_date=date(2026, 11, 14),
            status=status,
        )
        db.add(item)
        db.flush()
        return item

    return add


@pytest.fixture
def add_history(db, origin):
    def add(item: Item, *events: tuple[CustodyEvent, datetime]) -> None:
        db.add_all(
            CustodyRecord(item_id=item.id, event=event, collection_point_id=origin.id, at=at)
            for event, at in events
        )
        db.flush()

    return add


def test_count_by_status_groups_the_items(uow, add_item):
    add_item(ItemStatus.AVAILABLE)
    add_item(ItemStatus.AVAILABLE)
    add_item(ItemStatus.RETURNED)

    counts = uow.items.count_by_status()

    assert counts == {ItemStatus.AVAILABLE: 2, ItemStatus.RETURNED: 1}


def test_found_by_location_leaves_cancelled_items_out(uow, add_item, two_locations):
    library, canteen = two_locations
    add_item(ItemStatus.AVAILABLE, library)
    add_item(ItemStatus.REGISTERED, library)
    add_item(ItemStatus.RETURNED, canteen)
    # nunca chegou ao balcão: pode ter sido um registro por engano
    add_item(ItemStatus.CANCELLED, canteen)

    assert uow.items.count_found_by_location() == {library: 2, canteen: 1}


def test_lost_reports_by_location_counts_every_status(db, uow, refs, new_user, two_locations):
    library, canteen = two_locations
    category_id, _, color_id = refs
    owner = new_user("dono@example.com")
    for location_id, status in (
        (library, LostReportStatus.ATIVO),
        (library, LostReportStatus.ENCERRADO),
        (canteen, LostReportStatus.EXPIRADO),
    ):
        db.add(
            LostReport(
                user_id=owner.id,
                category_id=category_id,
                location_id=location_id,
                color_id=color_id,
                description="Garrafa",
                lost_date=date(2026, 11, 14),
                status=status,
            )
        )
    db.flush()

    assert uow.lost_reports.count_by_location() == {library: 2, canteen: 1}


def test_average_time_to_return_goes_from_receipt_to_return(uow, add_item, add_history):
    for days in (2, 4):
        item = add_item(ItemStatus.RETURNED)
        add_history(
            item,
            (CustodyEvent.RECEIPT, RECEIVED),
            (CustodyEvent.RETURN, RECEIVED + timedelta(days=days)),
        )
    # recebido e ainda no ponto: não entra na média
    waiting = add_item(ItemStatus.AVAILABLE)
    add_history(waiting, (CustodyEvent.RECEIPT, RECEIVED))

    assert uow.custody.average_time_to_return() == timedelta(days=3)


def test_average_time_to_return_is_none_without_returns(uow, add_item, add_history):
    item = add_item(ItemStatus.AVAILABLE)
    add_history(item, (CustodyEvent.RECEIPT, RECEIVED))

    assert uow.custody.average_time_to_return() is None
