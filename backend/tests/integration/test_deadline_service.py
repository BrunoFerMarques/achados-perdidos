from datetime import UTC, datetime, timedelta

import pytest

from domain.claims import ClaimStatus
from domain.items import ItemStatus
from domain.lost_reports import LostReportStatus
from domain.pickup import generate_code
from domain.roles import Role
from models import Claim, CustodyRecord
from services.deadline import DeadlineResult, DeadlineService
from services.match_handler import MatchHandler

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


@pytest.fixture
def owner(new_user):
    return new_user("owner@example.com")


@pytest.fixture
def claimant(new_user):
    return new_user("claimant@example.com")


@pytest.fixture
def admin(new_user, uow):
    user = new_user("admin@example.com")
    user.role = Role.ADMIN
    uow.commit()
    return user


@pytest.fixture
def deadline_service(uow, stopped_clock):
    handler = MatchHandler(uow)

    return DeadlineService(
        uow,
        stopped_clock,
        handler.on_item_available,
    )


@pytest.fixture
def registered_item(new_item, uow):
    def create(created_at):
        item = new_item(ItemStatus.REGISTERED)
        item.created_at = created_at

        item.history.append(
            CustodyRecord(
                event="registro",
                collection_point_id=item.collection_point_id,
                actor_id=None,
                at=created_at,
            )
        )

        uow.commit()
        return item

    return create


@pytest.fixture
def received_item(registered_item, admin, uow):
    def create(received_at, created_at=None):
        if created_at is None:
            created_at = received_at - timedelta(days=1)

        item = registered_item(created_at)

        item.receive(
            item.collection_point_id,
            by=admin.id,
            at=received_at,
        )

        uow.commit()
        return item

    return create


@pytest.fixture
def pending_claim(uow, claimant):
    def create(item):
        claim = Claim.submit(
            item,
            claimant.id,
            ["Azul", "Stanley"],
            1.0,
            at=NOW,
        )

        uow.claims.add(claim)
        uow.commit()

        assert claim.status == ClaimStatus.PENDING

        return claim

    return create


@pytest.fixture
def reserved_item(received_item, pending_claim, admin, uow):
    def create(approved_at, received_at=None):
        if received_at is None:
            received_at = approved_at - timedelta(days=1)

        item = received_item(received_at)
        claim = pending_claim(item)

        claim.approve(
            by=admin.id,
            at=approved_at,
            pickup_code=generate_code(),
        )

        uow.commit()

        assert claim.status == ClaimStatus.APPROVED
        assert item.status == ItemStatus.RESERVED

        return item, claim

    return create


def assert_last_event(item, event):
    record = item.history[-1]

    assert record.event == event
    assert record.actor_id is None
    assert record.at == NOW
    assert record.collection_point_id == item.collection_point_id


# ==============================================================================
# RN03: delivery deadline
# ==============================================================================


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (timedelta(days=6), ItemStatus.REGISTERED),
        (
            timedelta(days=7, seconds=-1),
            ItemStatus.REGISTERED,
        ),
        (timedelta(days=7), ItemStatus.CANCELLED),
        (timedelta(days=8), ItemStatus.CANCELLED),
    ],
)
def test_rn03_delivery_expiration_boundary(deadline_service, registered_item, elapsed, expected):
    item = registered_item(NOW - elapsed)

    result = deadline_service.run()

    assert item.status == expected

    if expected == ItemStatus.CANCELLED:
        assert result.cancelled_items == 1
        assert_last_event(item, "cancelamento")
    else:
        assert result.cancelled_items == 0
        assert len(item.history) == 1


def test_rn03_received_item_is_not_cancelled(deadline_service, received_item):
    item = received_item(
        received_at=NOW - timedelta(days=1),
        created_at=NOW - timedelta(days=10),
    )

    result = deadline_service.run()

    assert result.cancelled_items == 0
    assert item.status == ItemStatus.AVAILABLE


# ==============================================================================
# RN04: custody deadline
# ==============================================================================


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (timedelta(days=59), ItemStatus.AVAILABLE),
        (
            timedelta(days=60, seconds=-1),
            ItemStatus.AVAILABLE,
        ),
        (timedelta(days=60), ItemStatus.EXPIRED),
        (timedelta(days=61), ItemStatus.EXPIRED),
    ],
)
def test_rn04_custody_expiration_boundary(deadline_service, received_item, elapsed, expected):
    item = received_item(NOW - elapsed)

    result = deadline_service.run()

    assert item.status == expected

    if expected == ItemStatus.EXPIRED:
        assert result.expired_items == 1
        assert_last_event(item, "expiracao")
    else:
        assert result.expired_items == 0
        assert len(item.history) == 2


def test_rn04_custody_counts_from_receipt_not_registration(deadline_service, received_item):
    item = received_item(
        received_at=NOW - timedelta(days=59),
        created_at=NOW - timedelta(days=65),
    )

    result = deadline_service.run()

    assert result.expired_items == 0
    assert item.status == ItemStatus.AVAILABLE


def test_rn04_pending_claim_prevents_custody_expiration(
    deadline_service, received_item, pending_claim
):
    item = received_item(NOW - timedelta(days=61))
    claim = pending_claim(item)

    result = deadline_service.run()

    assert result.expired_items == 0
    assert item.status == ItemStatus.AVAILABLE
    assert claim.status == ClaimStatus.PENDING


def test_rn04_reserved_item_does_not_expire(deadline_service, reserved_item):
    item, claim = reserved_item(
        approved_at=NOW - timedelta(days=1),
        received_at=NOW - timedelta(days=61),
    )

    result = deadline_service.run()

    assert result.expired_items == 0
    assert result.expired_claims == 0
    assert item.status == ItemStatus.RESERVED
    assert claim.status == ClaimStatus.APPROVED


def test_rn04_item_without_receipt_does_not_expire(deadline_service, new_item, uow):
    item = new_item(ItemStatus.AVAILABLE)
    item.created_at = NOW - timedelta(days=90)
    uow.commit()

    result = deadline_service.run()

    assert result.expired_items == 0
    assert item.status == ItemStatus.AVAILABLE


# ==============================================================================
# RN33: lost report expiration
# ==============================================================================


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (59, LostReportStatus.ATIVO),
        (60, LostReportStatus.EXPIRADO),
        (61, LostReportStatus.EXPIRADO),
    ],
)
def test_rn33_report_expiration_boundary(deadline_service, new_report, owner, uow, days, expected):
    report = new_report(owner)
    report.created_at = NOW - timedelta(days=days)
    uow.commit()

    result = deadline_service.run()

    assert report.status == expected

    if expected == LostReportStatus.EXPIRADO:
        assert result.expired_reports == 1
    else:
        assert result.expired_reports == 0


@pytest.mark.parametrize(
    "status",
    [
        LostReportStatus.ENCERRADO,
        LostReportStatus.EXPIRADO,
    ],
)
def test_rn33_inactive_reports_are_not_changed(deadline_service, new_report, owner, uow, status):
    report = new_report(owner, status=status)
    report.created_at = NOW - timedelta(days=90)
    uow.commit()

    result = deadline_service.run()

    assert result.expired_reports == 0
    assert report.status == status


# ==============================================================================
# RN44: reservation expiration
# ==============================================================================


@pytest.mark.parametrize(
    ("elapsed", "expired"),
    [
        (timedelta(days=4), False),
        (timedelta(days=5, seconds=-1), False),
        (timedelta(days=5), True),
        (timedelta(days=6), True),
    ],
)
def test_rn44_reservation_expiration_boundary(deadline_service, reserved_item, elapsed, expired):
    item, claim = reserved_item(NOW - elapsed)

    result = deadline_service.run()

    if expired:
        assert result.expired_claims == 1
        assert claim.status == ClaimStatus.EXPIRED
        assert item.status == ItemStatus.AVAILABLE

        assert_last_event(item, "liberacao")
    else:
        assert result.expired_claims == 0
        assert claim.status == ClaimStatus.APPROVED
        assert item.status == ItemStatus.RESERVED


def test_rn44_pending_claim_is_not_expired(deadline_service, received_item, pending_claim, uow):
    item = received_item(NOW - timedelta(days=10))
    claim = pending_claim(item)

    claim.created_at = NOW - timedelta(days=8)
    uow.commit()

    result = deadline_service.run()

    assert result.expired_claims == 0
    assert claim.status == ClaimStatus.PENDING
    assert item.status == ItemStatus.AVAILABLE


# ==============================================================================
# RN30 and RN31: matching after reservation expiration
# ==============================================================================


def test_rn30_expired_reservation_triggers_match(
    deadline_service, reserved_item, new_report, owner, uow
):
    item, claim = reserved_item(NOW - timedelta(days=5))
    report = new_report(owner)

    report.created_at = NOW - timedelta(days=1)
    uow.commit()

    assert uow.notifications.list_by_user(owner.id) == []

    result = deadline_service.run()

    assert result.expired_claims == 1
    assert claim.status == ClaimStatus.EXPIRED
    assert item.status == ItemStatus.AVAILABLE

    [notification] = uow.notifications.list_by_user(owner.id)

    assert notification.item_id == item.id
    assert notification.lost_report_id == report.id


def test_rn31_reservation_expiration_does_not_duplicate_notification(
    deadline_service, reserved_item, new_report, owner, uow
):
    item, claim = reserved_item(NOW - timedelta(days=5))
    report = new_report(owner)

    report.created_at = NOW - timedelta(days=1)

    uow.notifications.create_if_not_exists(report.id, item.id)
    uow.commit()

    result = deadline_service.run()

    assert result.expired_claims == 1
    assert claim.status == ClaimStatus.EXPIRED

    notifications = uow.notifications.list_by_user(owner.id)

    assert len(notifications) == 1
    assert notifications[0].item_id == item.id
    assert notifications[0].lost_report_id == report.id


def test_expired_report_is_not_notified_after_reservation_expires(
    deadline_service, reserved_item, new_report, owner, uow
):
    item, claim = reserved_item(NOW - timedelta(days=5))

    report = new_report(owner)
    report.created_at = NOW - timedelta(days=60)
    uow.commit()

    result = deadline_service.run()

    assert result.expired_reports == 1
    assert result.expired_claims == 1

    assert report.status == LostReportStatus.EXPIRADO
    assert claim.status == ClaimStatus.EXPIRED
    assert item.status == ItemStatus.AVAILABLE

    assert uow.notifications.list_by_user(owner.id) == []


def test_released_item_with_expired_custody_is_not_notified(
    deadline_service, reserved_item, new_report, owner, uow
):
    item, claim = reserved_item(
        approved_at=NOW - timedelta(days=5),
        received_at=NOW - timedelta(days=61),
    )

    report = new_report(owner)
    report.created_at = NOW - timedelta(days=1)
    uow.commit()

    result = deadline_service.run()

    assert result.expired_claims == 1
    assert result.expired_items == 1

    assert claim.status == ClaimStatus.EXPIRED
    assert item.status == ItemStatus.EXPIRED

    assert [record.event for record in item.history][-2:] == [
        "liberacao",
        "expiracao",
    ]

    assert uow.notifications.list_by_user(owner.id) == []


def test_match_failure_does_not_undo_reservation_expiration(
    db,
    deadline_service,
    reserved_item,
    new_report,
    owner,
    uow,
    monkeypatch,
):
    item, claim = reserved_item(NOW - timedelta(days=5))

    report = new_report(owner)
    report.created_at = NOW - timedelta(days=1)
    uow.commit()

    item_id = item.id
    claim_id = claim.id

    original = uow.notifications.create_if_not_exists

    def fail_after_insert(report_id, item_id):
        original(report_id, item_id)
        raise RuntimeError("Falha simulada no match")

    monkeypatch.setattr(
        uow.notifications,
        "create_if_not_exists",
        fail_after_insert,
    )

    result = deadline_service.run()

    db.expire_all()

    assert result.expired_claims == 1
    assert uow.claims.get(claim_id).status == ClaimStatus.EXPIRED
    assert uow.items.get(item_id).status == ItemStatus.AVAILABLE

    assert uow.notifications.list_by_user(owner.id) == []


# ==============================================================================
# Idempotency and full execution
# ==============================================================================


def test_running_twice_does_not_duplicate_transitions(
    deadline_service,
    registered_item,
    received_item,
    reserved_item,
    new_report,
    owner,
    uow,
):
    registered = registered_item(NOW - timedelta(days=7))
    available = received_item(NOW - timedelta(days=60))
    reserved, claim = reserved_item(NOW - timedelta(days=5))

    report = new_report(owner)
    report.created_at = NOW - timedelta(days=60)
    uow.commit()

    first = deadline_service.run()

    assert first == DeadlineResult(
        cancelled_items=1,
        expired_items=1,
        expired_claims=1,
        expired_reports=1,
    )

    assert registered.status == ItemStatus.CANCELLED
    assert available.status == ItemStatus.EXPIRED
    assert reserved.status == ItemStatus.AVAILABLE
    assert claim.status == ClaimStatus.EXPIRED
    assert report.status == LostReportStatus.EXPIRADO

    history_lengths = [len(item.history) for item in (registered, available, reserved)]

    second = deadline_service.run()

    assert second == DeadlineResult()

    assert [len(item.history) for item in (registered, available, reserved)] == history_lengths


def test_run_without_candidates_returns_empty_result(deadline_service):
    assert deadline_service.run() == DeadlineResult()
