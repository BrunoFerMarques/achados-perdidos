from pydantic import BaseModel, ConfigDict

from schemas.common import Name


class CollectionPointCreate(BaseModel):
    name: Name


class CollectionPointOut(BaseModel):
    # built from the CollectionPoint model returned by the services
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class AttendantLink(BaseModel):
    user_id: int
