from collections.abc import Callable

from domain.clock import Clock
from domain.deadlines import (
    DeadlineRun,
    custody_cutoff,
    pickup_cutoff,
    registration_cutoff,
)
from domain.items import ItemStatus
from domain.lost_reports import LostReportStatus, ensure_transition, is_expired
from domain.permissions import can_run_deadlines, ensure
from models import Item, User
from repositories.unit_of_work import UnitOfWork


class DeadlineService:
    """Os prazos automáticos (RN03, RN04, RN44, RN33). Ninguém pede: o relógio da API chama o
    run() de tempos em tempos (scheduler.py), e o admin pode chamar na hora (run_as).

    Rodar duas vezes seguidas não muda nada na segunda, porque cada prazo só pega o que ainda
    está no status de antes. As linhas do histórico saem sem responsável (actor_id NULL): quem
    agiu foi o prazo, não uma pessoa."""

    def __init__(
        self,
        uow: UnitOfWork,
        clock: Clock,
        on_item_available: Callable[[Item], None] | None = None,
    ):
        self._uow = uow
        self._clock = clock
        self._on_item_available = on_item_available

    def run_as(self, actor: User) -> DeadlineRun:
        ensure(can_run_deadlines(actor))
        return self.run()

    def run(self) -> DeadlineRun:
        now = self._clock.now()

        # RN03: registrado há 7 dias e nunca levado ao balcão
        cancelled = self._uow.items.lock_registered_before(registration_cutoff(now))
        for item in cancelled:
            item.transition_to(ItemStatus.CANCELLED, by=None, at=now)

        # RN04: 60 dias na prateleira desde o recebimento, sem reivindicação pendente
        expired = self._uow.items.lock_received_before(custody_cutoff(now))
        for item in expired:
            item.transition_to(ItemStatus.EXPIRED, by=None, at=now)

        # RN44: aprovada há 5 dias e não retirada; o item volta pra prateleira (liberação).
        # Depois do RN04 de propósito: o item liberado agora só pode expirar na próxima rodada
        claims = self._uow.claims.lock_approved_before(pickup_cutoff(now))
        for claim in claims:
            claim.expire(at=now)

        # RN33: relato ativo há 60 dias
        reports = [r for r in self._uow.lost_reports.lock_active() if is_expired(r.created_at, now)]
        for report in reports:
            ensure_transition(LostReportStatus(report.status), LostReportStatus.EXPIRADO)
            report.status = LostReportStatus.EXPIRADO

        # um commit só: ou os quatro prazos valem, ou nenhum
        self._uow.commit()

        # RN30: o item liberado está disponível de novo, então o match roda; depois do commit,
        # pra um match com erro nunca desfazer os prazos
        if self._on_item_available is not None:
            for claim in claims:
                self._on_item_available(claim.item)

        return DeadlineRun(
            cancelled_items=len(cancelled),
            expired_items=len(expired),
            expired_claims=len(claims),
            expired_reports=len(reports),
        )
