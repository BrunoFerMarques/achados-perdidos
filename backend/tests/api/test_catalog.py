# as três listas fixas (categorias, locais e cores): o admin acrescenta e renomeia
import os

import psycopg
import pytest

from domain.roles import Role

ADMIN = {"name": "Admin", "email": "admin@example.com", "password": "senha-do-admin"}
ANA = {"name": "Ana Lima", "email": "ana@example.com", "password": "senha-forte"}
MARIA = {"name": "Maria Silva", "email": "maria@example.com", "password": "senha-forte"}

LISTS = ["categories", "locations", "colors"]


@pytest.fixture(autouse=True)
def restore_lists(test_database):
    """As listas vêm das migrações e o TRUNCATE dos outros testes não mexe nelas, então cada
    teste devolve as três como estavam: apaga o que criou e volta os nomes trocados."""
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        before = {
            table: conn.execute(f"SELECT id, name FROM {table}").fetchall() for table in LISTS
        }
    yield
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        # antes, os itens e relatos que apontam para uma entrada nova (o mesmo TRUNCATE do
        # conftest, que só roda depois deste)
        conn.execute("TRUNCATE users, collection_points RESTART IDENTITY CASCADE")
        for table, rows in before.items():
            ids = [row[0] for row in rows]
            conn.execute(f"DELETE FROM {table} WHERE NOT (id = ANY(%s))", (ids,))
            # dois passos, pra uma troca de nomes entre duas entradas não esbarrar no nome único
            conn.execute(f"UPDATE {table} SET name = name || ' (antes)'")
            for entry_id, name in rows:
                conn.execute(f"UPDATE {table} SET name = %s WHERE id = %s", (name, entry_id))


@pytest.fixture
def admin(signup):
    return signup(ADMIN, Role.ADMIN)


def names(client, kind: str) -> list[str]:
    return [entry["name"] for entry in client.get(f"/v1/{kind}").json()]


def first_id(client, kind: str, but: str | None = None) -> int:
    return next(e["id"] for e in client.get(f"/v1/{kind}").json() if e["name"] != but)


def create(client, account, kind: str, name: str):
    return client.post(f"/v1/{kind}", json={"name": name}, headers=account.headers)


def rename(client, account, kind: str, entry_id: int, name: str):
    return client.patch(f"/v1/{kind}/{entry_id}", json={"name": name}, headers=account.headers)


@pytest.mark.parametrize("kind", LISTS)
def test_admin_adds_an_entry(client, admin, kind):
    response = create(client, admin, kind, "  Laboratório de Química  ")

    assert response.status_code == 201
    # os espaços nas pontas saem
    assert response.json()["name"] == "Laboratório de Química"
    assert "Laboratório de Química" in names(client, kind)


@pytest.mark.parametrize("kind", LISTS)
def test_repeated_name_is_409(client, admin, kind):
    existing = names(client, kind)[0]

    assert create(client, admin, kind, existing).status_code == 409


@pytest.mark.parametrize("kind", LISTS)
def test_blank_name_is_422(client, admin, kind):
    assert create(client, admin, kind, "   ").status_code == 422


@pytest.mark.parametrize("kind", LISTS)
def test_admin_renames_an_entry(client, admin, kind):
    entry_id = first_id(client, kind, but="Documentos")

    response = rename(client, admin, kind, entry_id, "Nome novo")

    assert response.status_code == 200
    assert response.json() == {"id": entry_id, "name": "Nome novo"}


@pytest.mark.parametrize("kind", LISTS)
def test_renaming_to_a_name_in_use_is_409(client, admin, kind):
    # duas entradas que não são Documentos, pra o 409 ser o do nome repetido
    one, other = [e for e in client.get(f"/v1/{kind}").json() if e["name"] != "Documentos"][:2]

    assert rename(client, admin, kind, one["id"], other["name"]).status_code == 409


@pytest.mark.parametrize("kind", LISTS)
def test_unknown_entry_is_404(client, admin, kind):
    assert rename(client, admin, kind, 999_999, "Qualquer").status_code == 404


@pytest.mark.parametrize("kind", LISTS)
@pytest.mark.parametrize(("who", "role"), [(MARIA, Role.USUARIO), (ANA, Role.ATENDENTE)])
def test_only_the_admin_changes_the_lists(client, signup, kind, who, role):
    account = signup(who, role)
    entry_id = first_id(client, kind)

    assert create(client, account, kind, "Novo").status_code == 403
    assert rename(client, account, kind, entry_id, "Novo").status_code == 403


@pytest.mark.parametrize("kind", LISTS)
def test_changing_the_lists_requires_login(client, kind):
    assert client.post(f"/v1/{kind}", json={"name": "Novo"}).status_code == 401


def test_rn52_documents_category_cannot_be_renamed(client, admin):
    # o mural esconde os documentos pelo nome da categoria
    documents = next(
        c["id"] for c in client.get("/v1/categories").json() if c["name"] == "Documentos"
    )

    response = rename(client, admin, "categories", documents, "Papéis")

    assert response.status_code == 409
    assert "Documentos" in names(client, "categories")


def test_new_category_can_be_used_to_register_an_item(client, admin, signup):
    point = client.post("/v1/collection-points", json={"name": "Biblioteca"}, headers=admin.headers)
    category = create(client, admin, "categories", "Instrumentos musicais").json()["id"]
    maria = signup(MARIA)
    body = {
        "category_id": category,
        "location_id": first_id(client, "locations"),
        "color_id": first_id(client, "colors"),
        "collection_point_id": point.json()["id"],
        "description": "Violão com capa preta",
        "found_date": "2026-11-14",
    }

    response = client.post("/v1/items", json=body, headers=maria.headers)

    assert response.status_code == 201
    assert response.json()["category_id"] == category
