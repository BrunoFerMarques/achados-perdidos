from collections.abc import Sequence

from domain.errors import (
    CategoryInactive,
    CategoryNotFound,
    ColorInactive,
    ColorNotFound,
    ConflictError,
    LocationInactive,
    LocationNotFound,
    NotFoundError,
)
from domain.permissions import can_manage_catalog, ensure
from domain.verification import normalize
from models import Category, Color, Location, User
from repositories.base import NamedRepository
from repositories.unit_of_work import UnitOfWork


class CatalogService[T: (Category, Location, Color)]:
    """Categorias, locais e cores: listas fixas que valem para todos os pontos, e só o admin muda
    (scope §8). Nada é apagado: desativada, a entrada sai dos formulários e continua nos itens e
    relatos que já a usam, e por isso a lista pública traz todas."""

    not_found: type[NotFoundError]
    name_exists: type[ConflictError]

    def __init__(self, uow: UnitOfWork, entries: NamedRepository[T]):
        self._uow = uow
        self._entries = entries

    def list_all(self) -> Sequence[T]:
        return self._entries.list_all()

    def create(self, actor: User, name: str) -> T:
        ensure(can_manage_catalog(actor))
        self._check_change(None, name, None)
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

    def _check_change(self, entry: T | None, name: str | None, active: bool | None) -> None:
        """Confere a entrada nova (entry None) ou a mudança. Template Method: uma lista com regra
        própria sobrescreve e chama esta."""
        if name is None:
            return
        # "celular" ao lado de "Celular", ou "Eletronicos" de "Eletrônicos", dividiria os itens
        # em duas entradas, e o match não casaria uma com a outra; o UNIQUE do banco só pega o
        # nome idêntico
        taken = {normalize(other.name) for other in self._entries.list_all() if other is not entry}
        if normalize(name) in taken:
            raise self.name_exists()


def check_choices(uow: UnitOfWork, category_id: int, location_id: int, color_id: int) -> None:
    """O item e o relato de perda escolhem uma entrada de cada lista. Um id que não existe é 404,
    e não um erro de chave estrangeira (500); uma entrada desativada é 422."""
    for entry, not_found, inactive in (
        (uow.categories.get(category_id), CategoryNotFound, CategoryInactive),
        (uow.locations.get(location_id), LocationNotFound, LocationInactive),
        (uow.colors.get(color_id), ColorNotFound, ColorInactive),
    ):
        if entry is None:
            raise not_found()
        if not entry.active:
            raise inactive()
