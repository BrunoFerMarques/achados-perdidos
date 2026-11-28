from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from domain.custody import CustodyEvent
from domain.items import ItemStatus
from domain.lost_reports import LostReportStatus
from domain.roles import Role
from models import CollectionPoint, CustodyRecord, Item, Location
from models.lost_report import LostReport
from services.report import LocationCount, ReportService

RECEIVED = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


@pytest.fixture
def two_locations(db) -> tuple[int, int]:
    first, second = db.scalars(select(Location.id).order_by(Location.id).limit(2))
    return first, second


@pytest.fixture
def add_item(db, refs, origin):
    def add(
        status: ItemStatus, location_id: int | None = None, transfer_to_id: int | None = None
    ) -> Item:
        category_id, default_location, color_id = refs
        item = Item(
            category_id=category_id,
            location_id=location_id or default_location,
            color_id=color_id,
            collection_point_id=origin.id,
            transfer_to_id=transfer_to_id,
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


@pytest.fixture
def destination(db) -> CollectionPoint:
    point = CollectionPoint(name="Restaurante")
    db.add(point)
    db.flush()
    return point


@pytest.fixture
def one_item_per_status(add_item, destination) -> None:
    """Um item em cada status, todos achados no mesmo local."""
    for status in set(ItemStatus) - {ItemStatus.IN_TRANSFER}:
        add_item(status)
    # a constraint exige o destino enquanto o item está em transferência
    add_item(ItemStatus.IN_TRANSFER, transfer_to_id=destination.id)


def test_count_by_status_keeps_the_items_that_never_reached_or_already_left_a_point(
    uow, one_item_per_status
):
    assert uow.items.count_by_status() == dict.fromkeys(ItemStatus, 1)


def test_found_by_location_counts_every_status_but_cancelled(uow, refs, one_item_per_status):
    _, location_id, _ = refs

    assert uow.items.count_found_by_location() == {location_id: len(ItemStatus) - 1}


def test_average_time_to_return_mixes_days_and_hours(uow, add_item, add_history):
    for duration in (timedelta(hours=12), timedelta(days=1), timedelta(days=2, hours=6)):
        item = add_item(ItemStatus.RETURNED)
        add_history(
            item, (CustodyEvent.RECEIPT, RECEIVED), (CustodyEvent.RETURN, RECEIVED + duration)
        )

    # (12h + 24h + 54h) / 3: o Postgres soma dias e horas em campos separados do interval
    assert uow.custody.average_time_to_return() == timedelta(hours=30)


def test_average_time_to_return_leaves_expired_and_disposed_items_out(uow, add_item, add_history):
    returned = add_item(ItemStatus.RETURNED)
    add_history(
        returned,
        (CustodyEvent.RECEIPT, RECEIVED),
        (CustodyEvent.RETURN, RECEIVED + timedelta(days=2)),
    )
    expired = add_item(ItemStatus.EXPIRED)
    add_history(
        expired,
        (CustodyEvent.RECEIPT, RECEIVED),
        (CustodyEvent.EXPIRATION, RECEIVED + timedelta(days=60)),
    )
    disposed = add_item(ItemStatus.DISPOSED)
    add_history(
        disposed,
        (CustodyEvent.RECEIPT, RECEIVED),
        (CustodyEvent.EXPIRATION, RECEIVED + timedelta(days=60)),
        (CustodyEvent.DISPOSAL, RECEIVED + timedelta(days=70)),
    )

    assert uow.custody.average_time_to_return() == timedelta(days=2)


def test_summary_puts_each_item_in_one_group(uow, refs, new_user, one_item_per_status):
    _, location_id, _ = refs
    admin = new_user("admin@example.com")
    admin.role = Role.ADMIN

    report = ReportService(uow).summary(admin)

    # em triagem, disponível, em transferência e reservado ainda estão num ponto
    assert report.in_custody == 4
    assert (report.returned, report.expired, report.disposed, report.left) == (1, 1, 1, 3)
    assert report.return_rate == pytest.approx(1 / 3)
    # o registrado ainda não chegou ao ponto, mas já é um achado; o cancelado não conta em nada
    assert report.found_by_location == [LocationCount(location_id, len(ItemStatus) - 1)]
    assert report.lost_by_location == []
