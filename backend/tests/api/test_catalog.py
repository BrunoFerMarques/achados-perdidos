# §8: categorias, locais e cores são listas fixas que só o admin muda; nada é apagado, e a
# categoria Documentos fica como está (RN52)
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from api import app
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
def test_list_is_public_sorted_by_name_and_says_whether_each_entry_is_active(client, catalog):
    response = client.get(catalog.url)

    assert response.status_code == 200
    names = [entry["name"] for entry in response.json()]
    assert names
    assert names == sorted(names)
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


# --- bordas do nome: o limite vale depois de tirar os espaços das pontas ---


@each_list
def test_name_with_120_characters_after_strip_is_accepted(client, admin, catalog):
    response = create(client, admin, catalog, "  " + "a" * 120 + "  ")

    assert response.status_code == 201
    assert response.json()["name"] == "a" * 120


@each_list
def test_name_with_121_characters_after_strip_is_422(client, admin, catalog):
    response = create(client, admin, catalog, " " + "b" * 121 + " ")

    assert response.status_code == 422
    assert "b" * 121 not in entries(client, catalog)


@each_list
@pytest.mark.parametrize(
    ("name", "status"), [("c" * 120, 200), ("  " + "c" * 120 + "  ", 200), ("c" * 121, 422)]
)
def test_rename_follows_the_same_length_limit(client, admin, catalog, name, status):
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], name=name)

    assert response.status_code == status


@each_list
def test_a_new_entry_always_starts_active(client, admin, catalog):
    # o corpo do POST só tem o nome; um "active" enviado é ignorado
    body = {"name": "Novo", "active": False}

    response = client.post(catalog.url, json=body, headers=admin.headers)

    assert response.status_code == 201
    assert response.json()["active"] is True


@pytest.mark.parametrize(
    ("catalog", "name"),
    [(CATEGORIES, "Biblioteca"), (LOCATIONS, "Documentos"), (COLORS, "Biblioteca")],
    ids=["categories", "locations", "colors"],
)
def test_a_name_is_unique_only_within_its_own_list(client, admin, catalog, name):
    # "Biblioteca" é um local e "Documentos" uma categoria das migrações
    response = create(client, admin, catalog, name)

    assert response.status_code == 201


@each_list
def test_name_of_a_deactivated_entry_is_still_taken(client, admin, catalog):
    # desativada continua na tabela: para usar de novo, o admin reativa em vez de recriar
    entry = create(client, admin, catalog, "Antigo").json()
    update(client, admin, catalog, entry["id"], active=False)

    response = create(client, admin, catalog, "Antigo")

    assert response.status_code == 409
    assert response.json() == {"detail": catalog.exists}
    assert entries(client, catalog)["Antigo"] == {**entry, "active": False}


# --- renomear: só maiúsculas, espaços e o próprio nome ---


@each_list
def test_rename_that_only_changes_case_is_accepted(client, admin, catalog):
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], name="bloco z")

    assert response.status_code == 200
    assert response.json() == {**entry, "name": "bloco z"}


@each_list
@pytest.mark.parametrize("name", ["Bloco Z", "  Bloco Z  "])
def test_renaming_to_its_own_name_keeps_the_entry(client, admin, catalog, name):
    # o próprio nome não conta como repetido
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], name=name)

    assert response.status_code == 200
    assert response.json() == entry


@each_list
def test_rename_and_deactivate_in_one_request(client, admin, catalog):
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], name="Bloco Y", active=False)

    assert response.status_code == 200
    assert response.json() == {**entry, "name": "Bloco Y", "active": False}
    assert entries(client, catalog)["Bloco Y"] == response.json()


@each_list
def test_deactivating_twice_keeps_it_deactivated(client, admin, catalog):
    entry = create(client, admin, catalog, "Bloco Z").json()

    first = update(client, admin, catalog, entry["id"], active=False)
    second = update(client, admin, catalog, entry["id"], active=False)

    assert second.status_code == 200
    assert first.json() == second.json() == {**entry, "active": False}


@each_list
@pytest.mark.parametrize("body", [{"name": 123}, {"name": ["Bloco"]}, {"active": "talvez"}])
def test_update_with_a_wrong_type_is_422(client, admin, catalog, body):
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], **body)

    assert response.status_code == 422
    assert entries(client, catalog)["Bloco Z"] == entry


@each_list
def test_update_with_a_non_numeric_id_is_422(client, admin, catalog):
    response = client.patch(f"{catalog.url}/abc", json={"active": False}, headers=admin.headers)

    assert response.status_code == 422


@each_list
@pytest.mark.parametrize("entry_id", [0, -1, 2**63 - 1])
def test_update_with_an_id_that_cannot_exist_is_404(client, admin, catalog, entry_id):
    response = update(client, admin, catalog, entry_id, active=False)

    assert response.status_code == 404
    assert response.json() == {"detail": catalog.not_found}


@each_list
def test_update_with_an_id_beyond_bigint_is_404(admin, catalog):
    # BUG: o id passa do BIGINT, o Postgres recusa o parâmetro ("bigint out of range") e a API
    # responde 500. Esperado: 404, como para 0 ou -1. Vem do CatalogService.update ->
    # Repository.get e acontece igual nas outras rotas /{id} (ex.: GET /v1/lost-reports/{id}).
    client = TestClient(app, raise_server_exceptions=False)

    response = update(client, admin, catalog, 2**63, active=False)

    assert response.status_code == 404


@each_list
@pytest.mark.parametrize("name", ["Bloco\x00Z", "Bloco​Z"])
def test_name_with_an_invisible_character_is_422(admin, catalog, name):
    # o Postgres não guarda NUL num TEXT (sem a validação do corpo, era um 500), e um caractere
    # de largura zero faria um nome que parece igual a outro
    client = TestClient(app, raise_server_exceptions=False)

    response = create(client, admin, catalog, name)

    assert response.status_code == 422


# --- desativada, sai dos formulários, mas o que já existe segue o fluxo ---


def put_on_the_wall(client, admin, item: dict):
    """Recebe e escreve as perguntas: o item fica disponível no mural."""
    url = f"/v1/items/{item['id']}"
    point = {"collection_point_id": item["collection_point_id"]}
    client.post(f"{url}/receive", json=point, headers=admin.headers)
    questions = [{"question": f"Pergunta {n}?", "answer": f"Resposta {n}"} for n in (1, 2)]
    return client.post(f"{url}/questions", json={"questions": questions}, headers=admin.headers)


def report_body(client, catalog: CatalogList, entry_id: int) -> dict:
    return {
        **choices(client),
        catalog.field: entry_id,
        "description": "Garrafa térmica azul",
        "lost_date": "2026-11-15",
    }


@each_list
def test_an_item_refused_for_a_deactivated_entry_is_not_saved(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    update(client, admin, catalog, entry["id"], active=False)

    register_item(client, admin, maria, {**choices(client), catalog.field: entry["id"]})

    assert client.get("/v1/items/mine", headers=maria.headers).json() == []


@each_list
def test_a_lost_report_refused_for_a_deactivated_entry_is_not_saved(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    update(client, admin, catalog, entry["id"], active=False)

    client.post(
        "/v1/lost-reports", json=report_body(client, catalog, entry["id"]), headers=maria.headers
    )

    assert client.get("/v1/lost-reports", headers=maria.headers).json() == []


@each_list
def test_an_item_registered_before_the_deactivation_still_reaches_the_wall(
    client, admin, maria, catalog
):
    # receber e escrever as perguntas não olham as listas de novo
    entry = create(client, admin, catalog, "Antigo").json()
    item = register_item(client, admin, maria, {**choices(client), catalog.field: entry["id"]})
    update(client, admin, catalog, entry["id"], active=False)

    response = put_on_the_wall(client, admin, item.json())

    assert response.status_code == 200
    assert response.json()["status"] == "disponivel"
    assert response.json()[catalog.field] == entry["id"]


@pytest.mark.parametrize("catalog", [CATEGORIES, LOCATIONS], ids=["categories", "locations"])
def test_public_listing_filters_by_a_deactivated_entry(client, admin, maria, catalog):
    # RN50: o item continua no mural, e o filtro pela entrada desativada o encontra
    entry = create(client, admin, catalog, "Antigo").json()
    item = register_item(client, admin, maria, {**choices(client), catalog.field: entry["id"]})
    put_on_the_wall(client, admin, item.json())
    update(client, admin, catalog, entry["id"], active=False)

    response = client.get("/v1/items", params={catalog.field: entry["id"]})

    assert response.status_code == 200
    assert [(i["id"], i[catalog.field]) for i in response.json()] == [
        (item.json()["id"], entry["id"])
    ]


@each_list
def test_deactivating_keeps_the_lost_reports_that_use_the_entry(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    report = client.post(
        "/v1/lost-reports", json=report_body(client, catalog, entry["id"]), headers=maria.headers
    ).json()

    update(client, admin, catalog, entry["id"], active=False)

    response = client.get(f"/v1/lost-reports/{report['id']}", headers=maria.headers)
    assert response.status_code == 200
    assert response.json() == report


@each_list
def test_a_lost_report_with_a_deactivated_entry_can_still_be_closed(client, admin, maria, catalog):
    entry = create(client, admin, catalog, "Antigo").json()
    report = client.post(
        "/v1/lost-reports", json=report_body(client, catalog, entry["id"]), headers=maria.headers
    ).json()
    update(client, admin, catalog, entry["id"], active=False)

    response = client.patch(f"/v1/lost-reports/{report['id']}/close", headers=maria.headers)

    assert response.status_code == 200
    assert response.json() == {**report, "status": "encerrado"}


# --- RN52: maiúsculas e espaços no nome da Documentos ---


@pytest.mark.parametrize("name", ["documentos", "DOCUMENTOS", "DocumentoS"])
def test_rn52_documents_category_refuses_a_case_only_rename(client, admin, name):
    # o mural compara o nome exato, então com "documentos" a descrição já iria para o mural
    before = documents(client)

    response = update(client, admin, CATEGORIES, before["id"], name=name)

    assert response.status_code == 409
    assert response.json() == PROTECTED
    assert documents(client) == before


def test_rn52_documents_category_accepts_its_name_with_spaces_around(client, admin):
    # o schema tira os espaços antes, então continua "Documentos"
    # BUG: na cópia de trabalho (não commitada), CategoryService._check_change roda
    # looks_like_documents(name) também quando a entrada é a própria Documentos e o nome não
    # muda, e responde 409 "Documentos ficam na categoria Documentos; escolha outro nome".
    # Esperado: 200, como em test_documents_category_accepts_a_change_that_keeps_it.
    before = documents(client)

    response = update(client, admin, CATEGORIES, before["id"], name="  Documentos  ")

    assert response.status_code == 200
    assert response.json() == before


def test_rn52_keeping_the_documents_name_does_not_allow_deactivating(client, admin):
    before = documents(client)

    response = update(client, admin, CATEGORIES, before["id"], name="Documentos", active=False)

    assert response.status_code == 409
    assert response.json() == PROTECTED
    assert documents(client) == before


def test_rn52_no_other_category_takes_the_documents_name(client, admin):
    entry = create(client, admin, CATEGORIES, "Papéis").json()

    response = update(client, admin, CATEGORIES, entry["id"], name="Documentos")

    assert response.status_code == 409
    assert response.json() == {"detail": CATEGORIES.exists}
    assert entries(client, CATEGORIES)["Papéis"] == entry


@pytest.mark.parametrize("name", ["documentos", "DOCUMENTOS", "Documentos pessoais"])
def test_rn52_no_new_category_imitates_the_documents_name(client, admin, name):
    # public_text e a busca comparam o nome exato: um RG registrado em "documentos" teria a
    # descrição no mural, o mesmo risco que fez a RN52 proibir renomear a Documentos
    response = create(client, admin, CATEGORIES, name)

    assert response.status_code == 409
    assert name not in entries(client, CATEGORIES)


def test_rn52_no_category_is_renamed_to_imitate_the_documents_name(client, admin):
    entry = create(client, admin, CATEGORIES, "Papéis").json()

    response = update(client, admin, CATEGORIES, entry["id"], name="documentos")

    assert response.status_code == 409
    assert entries(client, CATEGORIES)["Papéis"] == entry


# --- nomes que só mudam maiúsculas, acentos ou pontuação dividiriam a mesma entrada ---


@each_list
@pytest.mark.parametrize(
    "change", [str.lower, str.upper, lambda name: f"-{name}-"], ids=["lower", "upper", "dashes"]
)
def test_name_that_differs_only_in_case_or_punctuation_is_409(client, admin, catalog, change):
    # "chaves" ao lado de "Chaves" dividiria os itens em duas entradas e o match não casaria
    seeded = next(iter(entries(client, catalog)))

    response = create(client, admin, catalog, change(seeded))

    assert response.status_code == 409
    assert response.json() == {"detail": catalog.exists}


@each_list
def test_name_that_differs_only_in_accents_is_409(client, admin, catalog):
    create(client, admin, catalog, "Ginásio")

    response = create(client, admin, catalog, "Ginasio")

    assert response.status_code == 409
    assert response.json() == {"detail": catalog.exists}


@each_list
def test_rename_into_another_entry_with_other_case_is_409(client, admin, catalog):
    seeded = next(iter(entries(client, catalog)))
    entry = create(client, admin, catalog, "Bloco Z").json()

    response = update(client, admin, catalog, entry["id"], name=seeded.upper())

    assert response.status_code == 409
    assert response.json() == {"detail": catalog.exists}
    assert entries(client, catalog)["Bloco Z"] == entry


@pytest.mark.parametrize("catalog", [LOCATIONS, COLORS], ids=["locations", "colors"])
def test_rn52_protects_only_the_category(client, admin, catalog):
    # um local ou uma cor chamados "Documentos" são só um nome
    entry = create(client, admin, catalog, "Documentos").json()

    response = update(client, admin, catalog, entry["id"], name="Papéis", active=False)

    assert response.status_code == 200
    assert response.json() == {**entry, "name": "Papéis", "active": False}
