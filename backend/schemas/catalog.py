from pydantic import BaseModel, ConfigDict

from schemas.common import Name, PartialUpdate


class CatalogEntryCreate(BaseModel):
    name: Name


class CatalogEntryUpdate(PartialUpdate):
    name: Name | None = None
    active: bool | None = None


class CatalogEntryOut(BaseModel):
    """Uma categoria, um local ou uma cor, ativa ou não."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    active: bool
