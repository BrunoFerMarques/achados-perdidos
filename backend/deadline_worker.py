import argparse
import logging
import time

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from db import get_engine
from domain.clock import SystemClock
from repositories.unit_of_work import UnitOfWork
from services.deadline import DeadlineResult, DeadlineService
from services.match_handler import MatchHandler

logger = logging.getLogger(__name__)

DEFAULT_INTERVAL = 300


def run_once() -> DeadlineResult:
    """Execute one deadline processing cycle."""
    with Session(get_engine(), expire_on_commit=False) as session:
        uow = UnitOfWork(session)
        clock = SystemClock()
        handler = MatchHandler(uow)

        service = DeadlineService(
            uow,
            clock,
            handler.on_item_available,
        )

        result = service.run()

    logger.info(
        "Automacoes concluidas: "
        "entregas canceladas=%d, "
        "custodias expiradas=%d, "
        "reservas expiradas=%d, "
        "relatos expirados=%d",
        result.cancelled_items,
        result.expired_items,
        result.expired_claims,
        result.expired_reports,
    )

    return result


def run_forever(interval: int) -> None:
    """Process deadlines periodically until interrupted."""
    logger.info(
        "Worker de prazos iniciado. Intervalo: %d segundos.",
        interval,
    )

    try:
        while True:
            try:
                run_once()
            except Exception:
                logger.exception("Falha no processamento de prazos")

            time.sleep(interval)

    except KeyboardInterrupt:
        logger.info("Worker de prazos encerrado.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Process automatic deadline transitions.")

    parser.add_argument(
        "--once",
        action="store_true",
        help="Execute only one processing cycle.",
    )

    parser.add_argument(
        "--interval",
        type=int,
        default=DEFAULT_INTERVAL,
        help="Interval between processing cycles, in seconds.",
    )

    args = parser.parse_args()

    if args.interval <= 0:
        parser.error("--interval must be greater than zero")

    load_dotenv()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    if args.once:
        run_once()
    else:
        run_forever(args.interval)


if __name__ == "__main__":
    main()
