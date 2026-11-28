from collections.abc import Sequence

from domain.errors import (
    CategoryInactive,
    CategoryNotFound,
    ColorInactive,
    ColorNotFound,
    DomainError,
    LocationInactive,
    LocationNotFound,
    NotFoundError,
)
from domain.permissions import can_manage_catalog, ensure
from models import Category, Color, Location, User
from repositories.base import CatalogRepository
from repositories.unit_of_work import UnitOfWork


class CatalogService[T: (Category, Location, Color)]:
    """Categorias, locais e cores: listas fixas que valem para todos os pontos, e só o admin muda
    (§8). Nada é apagado: desativada, a entrada sai dos formulários e continua nos itens e
    relatos que já a usam."""

    not_found: type[NotFoundError]

    def __init__(self, uow: UnitOfWork, entries: CatalogRepository[T]):
        self._uow = uow
        self._entries = entries

    def list_all(self) -> Sequence[T]:
        # público, com as desativadas: as telas ainda mostram o nome delas nos itens antigos
        return self._entries.list_all()

    def create(self, actor: User, name: str) -> T:
        ensure(can_manage_catalog(actor))
        entry = self._entries.model(name=name)
        self._entries.add(entry)
        self._uow.commit()
        return entry

    def update(
        self, actor: User, entry_id: int, name: str | None = None, active: bool | None = None
    ) -> T:
        ensure(can_manage_catalog(actor))
        entry = self._entries.get(entry_id)
        if entry is None:
            raise self.not_found()
        self._check_change(entry, name, active)
        # None mantém o valor atual
        if name is not None:
            entry.name = name
        if active is not None:
            entry.active = active
        self._uow.commit()
        return entry

    def _check_change(self, entry: T, name: str | None, active: bool | None) -> None:
        """Uma lista que recusa alguma mudança sobrescreve isto; por padrão, tudo pode."""


def check_choices(uow: UnitOfWork, category_id: int, location_id: int, color_id: int) -> None:
    """O item e o relato de perda escolhem uma entrada de cada lista. Um id que não existe é 404,
    e não um erro de chave estrangeira (500); uma entrada desativada é 422."""
    choices: list[tuple[Category | Location | Color | None, type[DomainError], type[DomainError]]]
    choices = [
        (uow.categories.get(category_id), CategoryNotFound, CategoryInactive),
        (uow.locations.get(location_id), LocationNotFound, LocationInactive),
        (uow.colors.get(color_id), ColorNotFound, ColorInactive),
    ]
    for entry, not_found, inactive in choices:
        if entry is None:
            raise not_found()
        if not entry.active:
            raise inactive()
