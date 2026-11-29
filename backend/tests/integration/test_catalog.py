# §8: o CatalogService e o check_choices contra o banco, sem passar pela API
from dataclasses import dataclass

import pytest
from sqlalchemy import select

from domain.errors import (
    CategoryInactive,
    CategoryNameExists,
    CategoryNotFound,
    ColorInactive,
    ColorNameExists,
    ColorNotFound,
    DomainError,
    LocationInactive,
    LocationNameExists,
    LocationNotFound,
)
from domain.roles import Role
from models import Category, Color, Location, User
from services.catalog import check_choices
from services.category import CategoryService
from services.color import ColorService
from services.location import LocationService

MISSING_ID = 999_999_999


@dataclass(frozen=True)
class CatalogList:
    service: type
    model: type
    position: int  # o lugar desta lista nos argumentos do check_choices
    exists: type[DomainError]
    not_found: type[DomainError]
    inactive: type[DomainError]


CATEGORIES = CatalogList(
    CategoryService, Category, 0, CategoryNameExists, CategoryNotFound, CategoryInactive
)
LOCATIONS = CatalogList(
    LocationService, Location, 1, LocationNameExists, LocationNotFound, LocationInactive
)
COLORS = CatalogList(ColorService, Color, 2, ColorNameExists, ColorNotFound, ColorInactive)

each_list = pytest.mark.parametrize(
    "catalog", [CATEGORIES, LOCATIONS, COLORS], ids=["categories", "locations", "colors"]
)


@pytest.fixture
def admin():
    # o catálogo só olha o papel, então este admin nem vai para o banco
    return User(name="Admin", email="admin@example.com", password_hash="hash", role=Role.ADMIN)


def seeded_name(db, catalog: CatalogList) -> str:
    # as listas vêm preenchidas pelas migrações
    return db.scalar(select(catalog.model.name).order_by(catalog.model.id).limit(1))


def with_choice(refs: tuple[int, int, int], catalog: CatalogList, entry_id: int) -> list[int]:
    """Os ids de refs, com `entry_id` no lugar da lista testada."""
    ids = list(refs)
    ids[catalog.position] = entry_id
    return ids


# --- criar e mudar ---


@each_list
def test_created_entry_is_saved_active(db, uow, admin, catalog):
    entry = catalog.service(uow).create(admin, "Ginásio")

    db.expire_all()
    saved = db.get(catalog.model, entry.id)
    assert (saved.name, saved.active) == ("Ginásio", True)


@each_list
def test_repeated_name_raises_the_list_conflict(db, uow, admin, catalog):
    with pytest.raises(catalog.exists):
        catalog.service(uow).create(admin, seeded_name(db, catalog))


@each_list
def test_commit_turns_a_repeated_name_into_the_list_conflict(db, uow, catalog):
    # o service confere antes, mas dois pedidos ao mesmo tempo passam juntos pela conferência e
    # quem barra é o UNIQUE do banco (CONFLICTS do UnitOfWork)
    db.add(catalog.model(name=seeded_name(db, catalog)))

    with pytest.raises(catalog.exists):
        uow.commit()


@each_list
def test_list_all_brings_the_deactivated_entries(uow, admin, catalog):
    service = catalog.service(uow)
    service.create(admin, "Sala 1")
    old = service.create(admin, "Sala 2")
    service.update(admin, old.id, active=False)

    listed = {entry.name: entry.active for entry in service.list_all()}

    assert (listed["Sala 1"], listed["Sala 2"]) == (True, False)


@each_list
def test_update_without_fields_keeps_the_entry(db, uow, admin, catalog):
    # None mantém o valor: o schema barra o PATCH vazio, mas o service não depende disso
    service = catalog.service(uow)
    entry = service.create(admin, "Ginásio")

    service.update(admin, entry.id)

    db.expire_all()
    saved = db.get(catalog.model, entry.id)
    assert (saved.name, saved.active) == ("Ginásio", True)


@each_list
def test_update_of_a_missing_entry_raises_the_list_not_found(uow, admin, catalog):
    with pytest.raises(catalog.not_found):
        catalog.service(uow).update(admin, MISSING_ID, active=False)


# --- check_choices: o item e o relato escolhem uma entrada ativa de cada lista ---


def test_check_choices_accepts_active_entries(uow, refs):
    assert check_choices(uow, *refs) is None


@each_list
def test_check_choices_raises_the_list_not_found(uow, refs, catalog):
    # um id que não existe é 404, e não o erro da chave estrangeira (500)
    with pytest.raises(catalog.not_found):
        check_choices(uow, *with_choice(refs, catalog, MISSING_ID))


@each_list
def test_check_choices_raises_the_list_inactive(uow, admin, refs, catalog):
    service = catalog.service(uow)
    entry = service.create(admin, "Ginásio")
    service.update(admin, entry.id, active=False)

    with pytest.raises(catalog.inactive):
        check_choices(uow, *with_choice(refs, catalog, entry.id))


@each_list
def test_check_choices_accepts_a_reactivated_entry(uow, admin, refs, catalog):
    service = catalog.service(uow)
    entry = service.create(admin, "Ginásio")
    service.update(admin, entry.id, active=False)
    service.update(admin, entry.id, active=True)

    assert check_choices(uow, *with_choice(refs, catalog, entry.id)) is None
