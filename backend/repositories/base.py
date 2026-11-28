from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Base

# os ids são BIGINT: um número maior não existe, e o Postgres recusaria a consulta (500)
MAX_ID = 2**63 - 1


class Repository[T: Base]:
    """Acesso tipo coleção a um model. Consultas específicas ficam na subclasse."""

    model: type[T]

    def __init__(self, session: Session):
        self._session = session

    def add(self, entity: T) -> None:
        self._session.add(entity)

    def get(self, entity_id: int) -> T | None:
        if abs(entity_id) > MAX_ID:
            return None
        return self._session.get(self.model, entity_id)

    def delete(self, entity: T) -> None:
        self._session.delete(entity)


class NamedRepository[T: Base](Repository[T]):
    """Um model com nome único, listado em ordem de nome: as listas fixas e os pontos de coleta."""

    def list_all(self) -> Sequence[T]:
        stmt = select(self.model).order_by(self.model.name)
        return self._session.scalars(stmt).all()
