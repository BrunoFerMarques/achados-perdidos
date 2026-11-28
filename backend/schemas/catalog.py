from typing import Annotated

from pydantic import BaseModel, StringConstraints


class CatalogEntryIn(BaseModel):
    """O nome de uma categoria, local ou cor, ao criar ou renomear. Espaços nas pontas saem, e
    em branco é 422 antes do service rodar."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
