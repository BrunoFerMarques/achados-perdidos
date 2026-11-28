from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Base


class Repository[T: Base]:
    """Acesso tipo coleção a um model. Consultas específicas ficam na subclasse."""

    model: type[T]

    def __init__(self, session: Session):
        self._session = session

    def add(self, entity: T) -> None:
        self._session.add(entity)

    def get(self, entity_id: int) -> T | None:
        return self._session.get(self.model, entity_id)

    def delete(self, entity: T) -> None:
        self._session.delete(entity)


class CatalogRepository[T: Base](Repository[T]):
    """Uma das listas fixas (categorias, locais e cores), que têm só nome e se estão ativas."""

    def list_all(self) -> Sequence[T]:
        stmt = select(self.model).order_by(self.model.name)
        return self._session.scalars(stmt).all()
