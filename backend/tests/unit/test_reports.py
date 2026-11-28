from datetime import timedelta

import pytest

from domain.items import ItemStatus
from domain.reports import IN_CUSTODY, in_days, return_rate


@pytest.mark.parametrize(
    ("returned", "expired", "disposed", "rate"),
    [
        (3, 1, 0, 0.75),
        (1, 0, 1, 0.5),
        (0, 2, 2, 0.0),
        (4, 0, 0, 1.0),
    ],
)
def test_return_rate_is_the_share_of_the_items_that_left_the_point(
    returned, expired, disposed, rate
):
    assert return_rate(returned, expired, disposed) == rate


def test_return_rate_is_none_while_no_item_left_the_point():
    # zero de zero não é 0%: nenhum item teve a chance de voltar ou não
    assert return_rate(0, 0, 0) is None


@pytest.mark.parametrize(
    ("duration", "days"),
    [
        (timedelta(days=2), 2.0),
        (timedelta(days=1, hours=12), 1.5),
        (timedelta(hours=6), 0.25),
        (None, None),
    ],
)
def test_in_days(duration, days):
    assert in_days(duration) == days


def test_in_custody_is_what_is_at_a_point_and_has_not_left():
    assert IN_CUSTODY == {
        ItemStatus.IN_TRIAGE,
        ItemStatus.AVAILABLE,
        ItemStatus.IN_TRANSFER,
        ItemStatus.RESERVED,
    }
