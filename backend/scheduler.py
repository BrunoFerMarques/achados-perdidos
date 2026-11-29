"""O relógio dos prazos automáticos: roda o DeadlineService quando a API sobe e depois a cada
DEADLINES_EVERY_MINUTES minutos (15 se não definida; 0 desliga).

O Render grátis não tem tarefa agendada e dorme quando ninguém usa. Por isso a rodada fica dentro
da própria API: ao acordar, ela sobe, roda os prazos na hora e segue rodando enquanto estiver no
ar. O que venceu enquanto ela dormia é pego na primeira rodada, porque cada prazo compara datas,
não conta o tempo. Duas rodadas juntas (duas instâncias) não estragam nada: as linhas vencidas
ficam travadas até o commit, e a segunda não acha mais nada no status de antes.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import Session

from db import get_engine
from domain.clock import SystemClock
from repositories.unit_of_work import UnitOfWork
from services.deadline import DeadlineService
from services.match_handler import MatchHandler

logger = logging.getLogger(__name__)

DEFAULT_MINUTES = 15


def run_deadlines() -> None:
    # fora de um pedido não tem Depends, então a sessão e o service são montados aqui
    with Session(get_engine(), expire_on_commit=False) as session:
        uow = UnitOfWork(session)
        run = DeadlineService(uow, SystemClock(), MatchHandler(uow).on_item_available).run()
    logger.info("Prazos automáticos: %s", run)


async def _every(minutes: int) -> None:
    while True:
        try:
            # o SQLAlchemy daqui é síncrono: numa thread, pra não travar os pedidos da API
            await asyncio.to_thread(run_deadlines)
        except Exception:
            # banco fora do ar não derruba a API; a próxima rodada tenta de novo
            logger.exception("Erro nos prazos automáticos")
        await asyncio.sleep(minutes * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # o TestClient só roda isto dentro de um `with`, e os testes não usam, então não rodam prazos
    minutes = int(os.environ.get("DEADLINES_EVERY_MINUTES", DEFAULT_MINUTES))
    task = asyncio.create_task(_every(minutes)) if minutes > 0 else None
    yield
    if task is not None:
        task.cancel()
