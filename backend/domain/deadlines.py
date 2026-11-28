"""Prazos automáticos (seção 12 do diagrama): o que vence sozinho quando o tempo passa.

Cada prazo é uma conta de "começou em X, vence em X + prazo". Quem acha os vencidos no banco são
os repositories, e quem muda os status é o DeadlineService. Aqui ficam só os números e a conta,
pra dar pra testar sem banco.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from domain.pickup import PICKUP_WINDOW

# RN03: o achador tem 7 dias pra levar o item ao balcão
REGISTRATION_WINDOW = timedelta(days=7)
# RN04: o item fica 60 dias no ponto, contados do recebimento
CUSTODY_PERIOD = timedelta(days=60)


def cutoff(now: datetime, period: timedelta) -> datetime:
    """O instante antes do qual quem começou já venceu: começou em X, vence quando now >= X +
    period, ou seja, quando X <= now - period. É essa a conta que o repository faz no SQL."""
    return now - period


def registration_cutoff(now: datetime) -> datetime:
    # RN03: registrado até este instante e ainda não recebido
    return cutoff(now, REGISTRATION_WINDOW)


def custody_cutoff(now: datetime) -> datetime:
    # RN04: recebido até este instante e ainda na prateleira
    return cutoff(now, CUSTODY_PERIOD)


def pickup_cutoff(now: datetime) -> datetime:
    # RN44: aprovada até este instante e não retirada (o mesmo prazo que a retirada confere)
    return cutoff(now, PICKUP_WINDOW)


# RN33: o relato já tem a sua regra, is_expired em domain/lost_reports.py, que conta dias de
# calendário ("no dia 60"); o service usa ela mesma, pra não existirem duas contas do mesmo prazo


@dataclass(frozen=True)
class DeadlineRun:
    """Quanto cada prazo mudou numa rodada. Tudo zero é uma rodada normal: nada venceu."""

    cancelled_items: int = 0  # RN03
    expired_items: int = 0  # RN04
    expired_claims: int = 0  # RN44, e cada uma liberou o seu item
    expired_reports: int = 0  # RN33
