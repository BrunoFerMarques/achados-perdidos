from pydantic import BaseModel, ConfigDict


class LocationCountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    location_id: int
    lost_reports: int
    found_items: int


class ReportOut(BaseModel):
    """Os números do admin. A taxa vai de 0 a 1, e ela e a média são None enquanto nenhum item
    saiu do ponto ou foi devolvido."""

    model_config = ConfigDict(from_attributes=True)

    locations: list[LocationCountOut]
    in_custody: int
    returned: int
    expired: int
    disposed: int
    return_rate: float | None
    average_days_to_return: float | None
