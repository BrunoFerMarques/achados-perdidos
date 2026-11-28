import unicodedata
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, StringConstraints, model_validator


def _visible(name: str) -> str:
    # NUL derrubaria o banco (500), e um caractere invisível faria um nome em branco ou um
    # nome igual a outro; NFC junta o acento escrito de dois jeitos
    if any(unicodedata.category(char) in ("Cc", "Cf") for char in name):
        raise ValueError("O nome não pode ter caracteres invisíveis ou de controle")
    return unicodedata.normalize("NFC", name)


# o nome de uma pessoa, de um ponto de coleta ou de uma entrada do catálogo
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    AfterValidator(_visible),
]


class PartialUpdate(BaseModel):
    """Um PATCH: só muda o que foi enviado (None = mantém), e pelo menos um campo."""

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para atualizar")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Os campos não podem ser nulos")
        return self
