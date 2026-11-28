from pydantic import BaseModel, ConfigDict


class LocationCountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    location_id: int
    count: int


class ReportOut(BaseModel):
    """Os números do admin. Cada série traz só os locais com pelo menos um, do maior para o
    menor. A taxa vai de 0 a 1, e ela e a média são None enquanto nenhum item saiu do ponto ou
    foi devolvido."""

    model_config = ConfigDict(from_attributes=True)

    lost_by_location: list[LocationCountOut]
    found_by_location: list[LocationCountOut]
    in_custody: int
    returned: int
    expired: int
    disposed: int
    left: int
    return_rate: float | None
    average_days_to_return: float | None
