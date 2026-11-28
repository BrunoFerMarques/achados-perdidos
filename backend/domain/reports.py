"""Relatórios do admin (scope §13): contas puras sobre os números que o banco devolve."""

from datetime import timedelta

from domain.items import ItemStatus

# já está num ponto de coleta e ainda não saiu dele
IN_CUSTODY = frozenset(
    {ItemStatus.IN_TRIAGE, ItemStatus.AVAILABLE, ItemStatus.IN_TRANSFER, ItemStatus.RESERVED}
)


def return_rate(returned: int, expired: int, disposed: int) -> float | None:
    """Dos itens que já saíram do ponto, a parte que voltou ao dono. Os que ainda estão lá não
    contam: um item recebido ontem não é um item que o sistema falhou em devolver. None quando
    nenhum saiu ainda."""
    left = returned + expired + disposed
    return returned / left if left else None


def in_days(duration: timedelta | None) -> float | None:
    return None if duration is None else duration.total_seconds() / 86400
