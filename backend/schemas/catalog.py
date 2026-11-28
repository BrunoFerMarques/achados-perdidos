from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

EntryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class CatalogEntryCreate(BaseModel):
    name: EntryName


class CatalogEntryUpdate(BaseModel):
    # só muda o que foi enviado (None = mantém)
    name: EntryName | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para atualizar")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Os campos não podem ser nulos")
        return self


class CatalogEntryOut(BaseModel):
    """Uma categoria, um local ou uma cor. A lista pública traz também as desativadas, porque
    as telas ainda mostram o nome delas nos itens e relatos antigos."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    active: bool
