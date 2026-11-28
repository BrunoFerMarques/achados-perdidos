# prazos automáticos: as contas de "começou em X, vence em X + prazo", sem banco
from datetime import UTC, datetime, timedelta

from domain.deadlines import (
    CUSTODY_PERIOD,
    REGISTRATION_WINDOW,
    DeadlineRun,
    custody_cutoff,
    pickup_cutoff,
    registration_cutoff,
)
from domain.pickup import PICKUP_WINDOW, pickup_deadline

NOW = datetime(2026, 11, 28, 12, tzinfo=UTC)


def test_the_periods_are_the_ones_in_the_scope():
    # seção 12 do diagrama
    assert REGISTRATION_WINDOW == timedelta(days=7)  # RN03
    assert CUSTODY_PERIOD == timedelta(days=60)  # RN04
    assert PICKUP_WINDOW == timedelta(days=5)  # RN44


def test_rn03_registered_exactly_7_days_ago_is_due():
    cutoff = registration_cutoff(NOW)

    assert NOW - timedelta(days=7) <= cutoff
    assert not NOW - timedelta(days=6, hours=23) <= cutoff


def test_rn04_received_exactly_60_days_ago_is_due():
    cutoff = custody_cutoff(NOW)

    assert NOW - timedelta(days=60) <= cutoff
    assert not NOW - timedelta(days=59) <= cutoff


def test_rn44_the_cutoff_agrees_with_the_pickup_deadline():
    # a retirada recusa quando now >= deadline; o prazo automático tem que vencer no mesmo instante
    approved_at = NOW - PICKUP_WINDOW

    assert NOW >= pickup_deadline(approved_at)
    assert approved_at <= pickup_cutoff(NOW)
    later = approved_at + timedelta(seconds=1)
    assert NOW < pickup_deadline(later)
    assert not later <= pickup_cutoff(NOW)


def test_a_run_with_nothing_due_is_all_zero():
    assert DeadlineRun() == DeadlineRun(0, 0, 0, 0)
