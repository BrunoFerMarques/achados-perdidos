from datetime import UTC, datetime, timedelta

import pytest

from domain.deadlines import (
    custody_deadline,
    delivery_deadline,
    is_custody_expired,
    is_delivery_expired,
)

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)


def test_rn03_delivery_deadline_is_seven_days_after_registration():
    assert delivery_deadline(NOW) == NOW + timedelta(days=7)


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (timedelta(days=6), False),
        (timedelta(days=7, seconds=-1), False),
        (timedelta(days=7), True),
        (timedelta(days=8), True),
    ],
)
def test_rn03_delivery_expiration_boundary(elapsed, expected):
    assert is_delivery_expired(NOW, NOW + elapsed) is expected


def test_rn04_custody_deadline_is_sixty_days_after_receipt():
    assert custody_deadline(NOW) == NOW + timedelta(days=60)


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (timedelta(days=59), False),
        (timedelta(days=60, seconds=-1), False),
        (timedelta(days=60), True),
        (timedelta(days=61), True),
    ],
)
def test_rn04_custody_expiration_boundary(elapsed, expected):
    assert is_custody_expired(NOW, NOW + elapsed) is expected
