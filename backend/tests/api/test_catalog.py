# §8: categorias, locais e cores são listas fixas que só o admin muda; nada é apagado, e a
# categoria Documentos fica como está (RN52)
from dataclasses import dataclass

import pytest

from domain.roles import Role

ADMIN = {"name": "Admin", "email": "admin@example.com", "password": "senha-do-admin"}
MARIA = {"name": "Maria Silva", "email": "maria@example.com", "password": "senha-forte"}
ANA = {"name": "Ana Lima", "email": "ana@example.com", "password": "senha-forte"}

NOT_AUTHENTICATED = {"detail": "Não autenticado"}
PERMISSION_DENIED = {"detail": "Sem permissão para esta operação"}
PROTECTED = {"detail": "A categoria Documentos não pode ser renomeada nem desativada"}


@dataclass(frozen=True)
class CatalogList:
    url: str
    field: str  # o campo do item e do relato que aponta para a lista
    exists: str
    not_found: str
    inactive: str


CATEGORIES = CatalogList(
    "/v1/categories",
    "category_id",
    "Já existe uma categoria com este nome",
    "Categoria não encontrada",
    "Esta categoria foi desativada; escolha outra",
)
LOCATIONS = CatalogList(
    "/v1/locations",
    "location_id",
    "Já existe um local com este nome",
    "Local não encontrado",
    "Este local foi desativado; escolha outro",
)
COLORS = CatalogList(
    "/v1/colors",
    "color_id",
    "Já existe uma cor com este nome",
    "Cor não encontrada",
    "Esta cor foi desativada; escolha outra",
)

each_list = pytest.mark.parametrize(
    "catalog", [CATEGORIES, LOCATIONS, COLORS], ids=["categories", "locations", "colors"]
)


@pytest.fixture
def admin(signup):
    return signup(ADMIN, Role.ADMIN)


@pytest.fixture
def maria(signup):
    return signup(MARIA)


def create(client, admin, catalog: CatalogList, name: str):
    return client.post(catalog.url, json={"name": name}, headers=admin.headers)


def update(client, account, catalog: CatalogList, entry_id: int, **body):
    return client.patch(f"{catalog.url}/{entry_id}", json=body, headers=account.headers)


def entries(client, catalog: CatalogList) -> dict[str, dict]:
    return {entry["name"]: entry for entry in client.get(catalog.url).json()}


def first_active(client, url: str) -> int:
    return next(entry["id"] for entry in client.get(url).json() if entry["active"])


def choices(client) -> dict:
    """Uma escolha ativa de cada lista, que o teste troca pela que estiver testando."""
    return {
        "category_id": first_active(client, CATEGORIES.url),
        "location_id": first_active(client, LOCATIONS.url),
        "color_id": first_active(client, COLORS.url),
    }


def register_item(client, admin, finder, body: dict):
    point = client.post("/v1/collection-points", json={"name": "Biblioteca"}, headers=admin.headers)
    item = {
        **body,
        "collection_point_id": point.json()["id"],
        "description": "Garrafa azul com adesivo",
        "found_date": "2026-11-14",
    }
    return client.post("/v1/items", json=item, headers=finder.headers)


# --- a lista é pública e traz as desativadas, que ainda nomeiam os itens antigos ---


@each_list
def test_list_is_public_and_says_whether_each_entry_is_active(client, catalog):
    response = client.get(catalog.url)

    assert response.status_code == 200
    assert response.json()
    for entry in response.json():
        assert set(entry) == {"id", "name", "active"}
        assert entry["active"] is True


@each_list
def test_deactivated_entry_stays_on_the_list(client, admin, catalog):
    entry = create(client, admin, catalog, "Antigo").json()

    update(client, admin, catalog, entry["id"], active=False)

    assert entries(client, catalog)["Antigo"] == {**entry, "active": False}


# --- criar ---


@each_list
def test_admin_creates_an_entry(client, admin, catalog):
    response = create(client, admin, catalog, "  Laboratório de Química  ")

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Laboratório de Química"
    assert body["active"] is True
    assert entries(client, catalog)["Laboratório de Química"] == body


@each_list
@pytest.mark.parametrize("role", [Role.USUARIO, Role.ATENDENTE])
def test_only_the_admin_creates(client, signup, catalog, role):
    account = signup(ANA, role)

    response = client.post(catalog.url, json={"name": "Novo"}, headers=account.headers)

    assert response.status_code == 403
    assert response.json() == PERMISSION_DENIED
    assert "Novo" not in entries(client, catalog)


@each_list
def test_creating_needs_login(client, catalog):
    response = client.post(catalog.url, json={"name": "Novo"})

    assert response.status_code == 401
    assert response.json() == NOT_AUTHENTICATED


@each_list
def test_repeated_name_is_409(client, admin, catalog):
    seeded = next(iter(entries(client, catalog)))

    response = create(client, admin, catalog, seeded)

    assert response.status_code == 409
    assert response.json() == {"detail": catalog.exists}


@each_list
@pytest.mark.parametrize("name", ["", "   ", "a" * 121])
def test_name_must_have_1_to_120_characters(client, admin, catalog, name):
    assert create(client, admin, catalog, name).status_code == 422


@each_list
def test_name_with_120_characters_is_accepted(client, admin, catalog):
    assert create(client, admin, catalog, "a" * 120).status_code == 201


# --- renomear e desativar ---


@each_list
def test_admin_renames_an_entry(client, admin, catalog):
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], name="Bloco Y")

    assert response.status_code == 200
    assert response.json() == {**entry, "name": "Bloco Y"}
    assert "Bloco Z" not in entries(client, catalog)


@each_list
def test_renaming_to_a_name_in_use_is_409(client, admin, catalog):
    seeded = next(iter(entries(client, catalog)))
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], name=seeded)

    assert response.status_code == 409
    assert response.json() == {"detail": catalog.exists}
    assert entries(client, catalog)["Bloco Z"] == entry


@each_list
def test_admin_deactivates_and_reactivates_an_entry(client, admin, catalog):
    entry = create(client, admin, catalog, "Bloco Z").json()

    off = update(client, admin, catalog, entry["id"], active=False)
    on = update(client, admin, catalog, entry["id"], active=True)

    assert off.status_code == 200
    assert off.json()["active"] is False
    assert on.json() == entry


@each_list
def test_updating_a_missing_entry_is_404(client, admin, catalog):
    response = update(client, admin, catalog, 999999, name="Outro")

    assert response.status_code == 404
    assert response.json() == {"detail": catalog.not_found}


@each_list
@pytest.mark.parametrize("role", [Role.USUARIO, Role.ATENDENTE])
def test_only_the_admin_updates(client, signup, admin, catalog, role):
    entry = create(client, admin, catalog, "Bloco Z").json()
    account = signup(ANA, role)

    rename = update(client, account, catalog, entry["id"], name="Outro")
    deactivate = update(client, account, catalog, entry["id"], active=False)
    # a permissão vem antes da busca: quem não é admin não descobre quais ids existem
    missing = update(client, account, catalog, 999999, name="Outro")

    for response in (rename, deactivate, missing):
        assert response.status_code == 403
        assert response.json() == PERMISSION_DENIED
    assert entries(client, catalog)["Bloco Z"] == entry


@each_list
def test_updating_needs_login(client, admin, catalog):
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = client.patch(f"{catalog.url}/{entry['id']}", json={"active": False})

    assert response.status_code == 401
    assert entries(client, catalog)["Bloco Z"]["active"] is True


@each_list
@pytest.mark.parametrize("body", [{}, {"name": None}, {"active": None}, {"name": "  "}])
def test_update_needs_a_valid_field(client, admin, catalog, body):
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = client.patch(f"{catalog.url}/{entry['id']}", json=body, headers=admin.headers)

    assert response.status_code == 422
    assert entries(client, catalog)["Bloco Z"] == entry


# --- desativada, sai dos formulários e continua nos itens antigos ---


@each_list
def test_a_new_item_cannot_use_a_deactivated_entry(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    update(client, admin, catalog, entry["id"], active=False)

    response = register_item(client, admin, maria, {**choices(client), catalog.field: entry["id"]})

    assert response.status_code == 422
    assert response.json() == {"detail": catalog.inactive}


@each_list
def test_a_new_lost_report_cannot_use_a_deactivated_entry(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    update(client, admin, catalog, entry["id"], active=False)
    report = {
        **choices(client),
        catalog.field: entry["id"],
        "description": "Garrafa térmica azul",
        "lost_date": "2026-11-15",
    }

    response = client.post("/v1/lost-reports", json=report, headers=maria.headers)

    assert response.status_code == 422
    assert response.json() == {"detail": catalog.inactive}


@each_list
def test_deactivating_keeps_the_items_that_use_the_entry(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    item = register_item(client, admin, maria, {**choices(client), catalog.field: entry["id"]})

    update(client, admin, catalog, entry["id"], active=False)

    mine = client.get("/v1/items/mine", headers=maria.headers).json()
    assert [(i["id"], i[catalog.field]) for i in mine] == [(item.json()["id"], entry["id"])]


@each_list
def test_a_reactivated_entry_can_be_chosen_again(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    update(client, admin, catalog, entry["id"], active=False)
    update(client, admin, catalog, entry["id"], active=True)

    response = register_item(client, admin, maria, {**choices(client), catalog.field: entry["id"]})

    assert response.status_code == 201


# --- RN52: o mural esconde a descrição dos documentos pelo nome da categoria ---


def documents(client) -> dict:
    return entries(client, CATEGORIES)["Documentos"]


@pytest.mark.parametrize(
    "body", [{"name": "Documentos pessoais"}, {"active": False}, {"name": "RG", "active": True}]
)
def test_documents_category_is_not_renamed_nor_deactivated(client, admin, body):
    before = documents(client)

    response = update(client, admin, CATEGORIES, before["id"], **body)

    assert response.status_code == 409
    assert response.json() == PROTECTED
    assert documents(client) == before


@pytest.mark.parametrize("body", [{"name": "Documentos"}, {"active": True}])
def test_documents_category_accepts_a_change_that_keeps_it(client, admin, body):
    before = documents(client)

    response = update(client, admin, CATEGORIES, before["id"], **body)

    assert response.status_code == 200
    assert response.json() == before


def test_documents_category_rule_is_checked_after_permission(client, signup):
    # quem não é admin recebe 403, sem saber que a categoria é protegida
    ana = signup(ANA, Role.ATENDENTE)

    response = update(client, ana, CATEGORIES, documents(client)["id"], active=False)

    assert response.status_code == 403
    assert response.json() == PERMISSION_DENIED
