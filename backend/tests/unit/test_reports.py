# scope §13: as contas dos relatórios e os grupos de status que elas somam
from datetime import timedelta

import pytest

from domain.items import IN_CUSTODY_STATUSES, LEFT_POINT_STATUSES, ItemStatus
from domain.reports import in_days, return_rate

# registrado ainda não chegou ao balcão; cancelado é um registro desfeito
NEVER_AT_A_POINT = frozenset({ItemStatus.REGISTERED, ItemStatus.CANCELLED})


@pytest.mark.parametrize(
    ("returned", "left", "rate"),
    [
        (3, 4, 0.75),
        (1, 2, 0.5),
        (0, 4, 0.0),
        (4, 4, 1.0),
        (0, 1, 0.0),  # um item já basta para ter taxa, mesmo que seja 0%
        (1, 1, 1.0),
    ],
)
def test_return_rate_is_the_share_of_the_items_that_left_the_point(returned, left, rate):
    assert return_rate(returned, left) == rate


def test_return_rate_is_none_while_no_item_left_the_point():
    # zero de zero não é 0%: nenhum item teve a chance de voltar ou não
    assert return_rate(0, 0) is None


@pytest.mark.parametrize(
    ("duration", "days"),
    [
        (timedelta(days=2), 2.0),
        (timedelta(days=1, hours=12), 1.5),
        (timedelta(hours=6), 0.25),
        # devolvido no mesmo instante do recebimento: há média, e ela é zero
        (timedelta(0), 0.0),
        (None, None),
    ],
)
def test_in_days(duration, days):
    assert in_days(duration) == days


def test_left_the_point_is_returned_expired_or_disposed():
    # docs/diagrama.md §13: DEVOLVIDO, EXPIRADO ou DESTINADO
    assert LEFT_POINT_STATUSES == {ItemStatus.RETURNED, ItemStatus.EXPIRED, ItemStatus.DISPOSED}


def test_no_status_is_both_in_custody_and_gone_from_the_point():
    assert not IN_CUSTODY_STATUSES & LEFT_POINT_STATUSES


def test_every_status_has_a_place_in_the_report():
    # um status novo sem grupo sumiria dos números sem ninguém notar
    assert IN_CUSTODY_STATUSES | LEFT_POINT_STATUSES | NEVER_AT_A_POINT == set(ItemStatus)
