"""Relatórios do admin (scope §13): contas puras sobre os números que o banco devolve."""

from datetime import timedelta


def return_rate(returned: int, left: int) -> float | None:
    """Dos itens que já saíram do ponto (`left`), a parte que voltou ao dono. Os que ainda estão
    lá não contam: um item recebido ontem não é um item que o sistema falhou em devolver. None
    quando nenhum saiu ainda."""
    return returned / left if left else None


def in_days(duration: timedelta | None) -> float | None:
    return None if duration is None else duration / timedelta(days=1)
