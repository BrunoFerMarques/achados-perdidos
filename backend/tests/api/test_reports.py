# scope §13: os relatórios do admin, só pela API
from datetime import timedelta

import pytest

from domain.roles import Role

ADMIN = {"name": "Admin", "email": "admin@example.com", "password": "senha-do-admin"}
MARIA = {"name": "Maria Silva", "email": "maria@example.com", "password": "senha-forte"}
JOAO = {"name": "João Souza", "email": "joao@example.com", "password": "senha-forte"}
ANA = {"name": "Ana Lima", "email": "ana@example.com", "password": "senha-forte"}

URL = "/v1/reports"
QUESTIONS = [
    {"question": "Qual a cor da tampa?", "answer": "Azul"},
    {"question": "De que banda é o adesivo?", "answer": "Queen"},
]


@pytest.fixture
def admin(signup):
    return signup(ADMIN, Role.ADMIN)


@pytest.fixture
def maria(signup):
    return signup(MARIA)


@pytest.fixture
def joao(signup):
    return signup(JOAO)


@pytest.fixture
def ana(client, signup, admin, point):
    """Atendente da Biblioteca."""
    account = signup(ANA, Role.ATENDENTE)
    client.post(
        f"/v1/collection-points/{point}/attendants",
        json={"user_id": account.id},
        headers=admin.headers,
    )
    return account


@pytest.fixture
def point(client, admin):
    response = client.post(
        "/v1/collection-points", json={"name": "Biblioteca"}, headers=admin.headers
    )
    return response.json()["id"]


@pytest.fixture
def locations(client) -> list[int]:
    # em ordem de nome, como a API lista
    return [location["id"] for location in client.get("/v1/locations").json()]


def first(client, url: str) -> int:
    return client.get(url).json()[0]["id"]


def register(client, finder, point: int, location_id: int) -> int:
    body = {
        "category_id": first(client, "/v1/categories"),
        "location_id": location_id,
        "color_id": first(client, "/v1/colors"),
        "collection_point_id": point,
        "description": "Garrafa azul com adesivo",
        "found_date": "2026-11-14",
    }
    return client.post("/v1/items", json=body, headers=finder.headers).json()["id"]


def receive(client, ana, item: int, point: int) -> None:
    client.post(
        f"/v1/items/{item}/receive", json={"collection_point_id": point}, headers=ana.headers
    )


def give_back(client, ana, owner, item: int, point: int) -> None:
    """Perguntas, reivindicação, aprovação e retirada: o item volta ao dono."""
    client.post(f"/v1/items/{item}/questions", json={"questions": QUESTIONS}, headers=ana.headers)
    claim = client.post(
        "/v1/claims", json={"item_id": item, "answers": ["azul", "queen"]}, headers=owner.headers
    ).json()["id"]
    client.post(f"/v1/claims/{claim}/approve", headers=ana.headers)
    [mine] = client.get("/v1/claims/me", headers=owner.headers).json()
    response = client.post(
        f"/v1/claims/{claim}/pickup",
        json={
            "collection_point_id": point,
            "pickup_code": mine["pickup_code"],
            "document_checked": True,
        },
        headers=ana.headers,
    )
    assert response.status_code == 200


def report_loss(client, owner, location_id: int) -> None:
    body = {
        "category_id": first(client, "/v1/categories"),
        "location_id": location_id,
        "color_id": first(client, "/v1/colors"),
        "description": "Garrafa térmica azul",
        "lost_date": "2026-11-13",
    }
    assert client.post("/v1/lost-reports", json=body, headers=owner.headers).status_code == 201


# --- quem vê ---


def test_report_needs_login(client):
    response = client.get(URL)

    assert response.status_code == 401
    assert response.json() == {"detail": "Não autenticado"}


@pytest.mark.parametrize("role", [Role.USUARIO, Role.ATENDENTE])
def test_only_the_admin_sees_the_report(client, signup, role):
    account = signup(ANA, role)

    response = client.get(URL, headers=account.headers)

    assert response.status_code == 403
    assert response.json() == {"detail": "Sem permissão para esta operação"}


# --- os números ---


def test_report_without_any_item_has_zeros_and_no_rate(client, admin, locations):
    response = client.get(URL, headers=admin.headers)

    assert response.status_code == 200
    assert response.json() == {
        # nenhum local na frente de outro: ficam em ordem de nome
        "locations": [
            {"location_id": location, "lost_reports": 0, "found_items": 0} for location in locations
        ],
        "in_custody": 0,
        "returned": 0,
        "expired": 0,
        "disposed": 0,
        "return_rate": None,
        "average_days_to_return": None,
    }


def test_report_counts_losses_custody_and_the_time_to_give_back(
    client, admin, maria, joao, ana, point, locations, clock
):
    library, canteen = locations[0], locations[1]
    report_loss(client, joao, canteen)
    report_loss(client, joao, canteen)
    returned = register(client, maria, point, library)
    kept = register(client, maria, point, canteen)
    waiting = register(client, maria, point, library)  # nunca chega ao balcão

    receive(client, ana, returned, point)
    receive(client, ana, kept, point)
    clock.current += timedelta(days=3, hours=12)
    give_back(client, ana, joao, returned, point)

    body = client.get(URL, headers=admin.headers).json()

    # o local com mais relatos de perda vem primeiro
    assert body["locations"][:2] == [
        {"location_id": canteen, "lost_reports": 2, "found_items": 1},
        {"location_id": library, "lost_reports": 0, "found_items": 2},
    ]
    assert body["in_custody"] == 1  # o kept; o waiting ainda não chegou ao ponto
    assert body["returned"] == 1
    assert body["expired"] == 0
    assert body["disposed"] == 0
    # dos que já saíram do ponto, todos voltaram ao dono
    assert body["return_rate"] == 1.0
    # do recebimento até a retirada
    assert body["average_days_to_return"] == 3.5
    assert waiting  # registrado e contado só em found_items
