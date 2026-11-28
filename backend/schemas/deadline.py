from pydantic import BaseModel, ConfigDict


class DeadlineRunOut(BaseModel):
    """Quanto cada prazo mudou na rodada (domain/deadlines.py, DeadlineRun)."""

    model_config = ConfigDict(from_attributes=True)

    cancelled_items: int  # RN03
    expired_items: int  # RN04
    expired_claims: int  # RN44
    expired_reports: int  # RN33
