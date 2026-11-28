from fastapi import APIRouter

from dependencies import CurrentUserDep, DeadlineServiceDep
from schemas.deadline import DeadlineRunOut

router = APIRouter(prefix="/v1/deadlines", tags=["deadlines"])


@router.post("/run", response_model=DeadlineRunOut)
def run_deadlines(current_user: CurrentUserDep, deadlines: DeadlineServiceDep):
    # os prazos já rodam sozinhos (scheduler.py); aqui o admin roda na hora
    return deadlines.run_as(current_user)
