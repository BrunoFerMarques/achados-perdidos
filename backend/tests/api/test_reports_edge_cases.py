# scope §13: os casos de borda dos relatórios do admin, pela API. Expirado, destinado e
# cancelado ainda não têm rota, então os testes mudam o status direto no banco
import os
from datetime import timedelta

import psycopg
import pytest
from psycopg import sql

from domain.items import ItemStatus
from domain.lost_reports import LostReportStatus
from domain.roles import Role

ADMIN = {"name": "Admin", "email": "admin@example.com", "password": "senha-do-admin"}
MARIA = {"name": "Maria Silva", "email": "maria@example.com", "password": "senha-forte"}
JOAO = {"name": "João Souza", "email": "joao@example.com", "password": "senha-forte"}
BEATRIZ = {"name": "Beatriz Melo", "email": "beatriz@example.com", "password": "senha-forte"}
ANA = {"name": "Ana Lima", "email": "ana@example.com", "password": "senha-forte"}
CARLOS = {"name": "Carlos Reis", "email": "carlos@example.com", "password": "senha-forte"}

URL = "/v1/reports"
QUESTIONS = [
    {"question": "Qual a cor da tampa?", "answer": "Azul"},
    {"question": "De que banda é o adesivo?", "answer": "Queen"},
]
EMPTY_REPORT = {
    "lost_by_location": [],
    "found_by_location": [],
    "in_custody": 0,
    "returned": 0,
    "expired": 0,
    "disposed": 0,
    "left": 0,
    "return_rate": None,
    "average_days_to_return": None,
}


@pytest.fixture
def admin(signup):
    return signup(ADMIN, Role.ADMIN)


@pytest.fixture
def maria(signup):
    """Acha os itens."""
    return signup(MARIA)


@pytest.fixture
def joao(signup):
    """Perde e retira os itens."""
    return signup(JOAO)


@pytest.fixture
def beatriz(signup):
    """Retira o item quando o João desiste."""
    return signup(BEATRIZ)


def new_point(client, admin, name: str) -> int:
    response = client.post("/v1/collection-points", json={"name": name}, headers=admin.headers)
    return response.json()["id"]


def attendant_at(client, signup, admin, point_id: int, data: dict):
    account = signup(data, Role.ATENDENTE)
    client.post(
        f"/v1/collection-points/{point_id}/attendants",
        json={"user_id": account.id},
        headers=admin.headers,
    )
    return account


@pytest.fixture
def point(client, admin):
    return new_point(client, admin, "Biblioteca")


@pytest.fixture
def restaurant(client, admin):
    return new_point(client, admin, "Restaurante")


@pytest.fixture
def ana(client, signup, admin, point):
    """Atendente da Biblioteca."""
    return attendant_at(client, signup, admin, point, ANA)


@pytest.fixture
def carlos(client, signup, admin, restaurant):
    """Atendente do Restaurante."""
    return attendant_at(client, signup, admin, restaurant, CARLOS)


@pytest.fixture
def places(client) -> dict[str, int]:
    """O id de cada local pelo nome."""
    return {location["name"]: location["id"] for location in client.get("/v1/locations").json()}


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
    response = client.post("/v1/items", json=body, headers=finder.headers)
    assert response.status_code == 201
    return response.json()["id"]


def receive(client, attendant, item: int, point: int) -> None:
    response = client.post(
        f"/v1/items/{item}/receive", json={"collection_point_id": point}, headers=attendant.headers
    )
    assert response.status_code == 200


def publish(client, attendant, item: int) -> None:
    """As perguntas da triagem: o item vai para a prateleira."""
    response = client.post(
        f"/v1/items/{item}/questions", json={"questions": QUESTIONS}, headers=attendant.headers
    )
    assert response.status_code == 200


def claim_and_approve(client, attendant, owner, item: int) -> int:
    """Reivindicação com as respostas certas, aprovada no balcão: o item fica reservado."""
    response = client.post(
        "/v1/claims", json={"item_id": item, "answers": ["azul", "queen"]}, headers=owner.headers
    )
    assert response.status_code == 201
    claim = response.json()["id"]
    assert client.post(f"/v1/claims/{claim}/approve", headers=attendant.headers).status_code == 200
    return claim


def hand_over(client, attendant, owner, item: int, point: int) -> None:
    """Reivindicação, aprovação e retirada de um item que já está na prateleira."""
    claim = claim_and_approve(client, attendant, owner, item)
    [mine] = [
        c for c in client.get("/v1/claims/me", headers=owner.headers).json() if c["id"] == claim
    ]
    response = client.post(
        f"/v1/claims/{claim}/pickup",
        json={
            "collection_point_id": point,
            "pickup_code": mine["pickup_code"],
            "document_checked": True,
        },
        headers=attendant.headers,
    )
    assert response.status_code == 200


def give_back(client, attendant, owner, item: int, point: int) -> None:
    """Perguntas, reivindicação, aprovação e retirada: o item volta ao dono."""
    publish(client, attendant, item)
    hand_over(client, attendant, owner, item, point)


def report_loss(client, owner, location_id: int) -> int:
    body = {
        "category_id": first(client, "/v1/categories"),
        "location_id": location_id,
        "color_id": first(client, "/v1/colors"),
        "description": "Garrafa térmica azul",
        "lost_date": "2026-11-13",
    }
    response = client.post("/v1/lost-reports", json=body, headers=owner.headers)
    assert response.status_code == 201
    return response.json()["id"]


def set_status(table: str, row_id: int, status: str) -> None:
    """Muda o status direto no banco, para o que ainda não tem rota."""
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute(
            sql.SQL("UPDATE {} SET status = %s WHERE id = %s").format(sql.Identifier(table)),
            (status, row_id),
        )


def get_report(client, admin) -> dict:
    response = client.get(URL, headers=admin.headers)
    assert response.status_code == 200
    return response.json()


# --- o tempo até a devolução ---


def test_time_to_return_runs_from_the_receipt_across_a_transfer(
    client, admin, maria, joao, ana, carlos, point, restaurant, places, clock
):
    item = register(client, maria, point, places["Biblioteca"])
    receive(client, ana, item, point)
    publish(client, ana, item)
    clock.current += timedelta(days=1)
    response = client.post(
        f"/v1/items/{item}/transfer", json={"transfer_to_id": restaurant}, headers=ana.headers
    )
    assert response.status_code == 200
    clock.current += timedelta(days=1)
    assert client.post(f"/v1/items/{item}/arrive", headers=carlos.headers).status_code == 200
    clock.current += timedelta(days=2)
    hand_over(client, carlos, joao, item, restaurant)

    body = get_report(client, admin)

    # a chegada no Restaurante não é um novo recebimento: conta desde a Biblioteca
    assert body["average_days_to_return"] == 4.0
    assert body["returned"] == 1
    assert body["in_custody"] == 0


def test_item_in_transfer_counts_once_and_where_it_was_found(
    client, admin, maria, ana, point, restaurant, places, clock
):
    canteen = places["Cantina"]
    item = register(client, maria, point, canteen)
    receive(client, ana, item, point)
    publish(client, ana, item)
    response = client.post(
        f"/v1/items/{item}/transfer", json={"transfer_to_id": restaurant}, headers=ana.headers
    )
    assert response.status_code == 200

    body = get_report(client, admin)

    # a caminho do outro ponto ainda está sob custódia; o local é onde foi achado, não o ponto
    assert body["in_custody"] == 1
    assert body["found_by_location"] == [{"location_id": canteen, "count": 1}]


def test_cancelled_claim_puts_the_item_back_in_custody(
    client, admin, maria, joao, ana, point, places, clock
):
    item = register(client, maria, point, places["Biblioteca"])
    receive(client, ana, item, point)
    publish(client, ana, item)
    claim = claim_and_approve(client, ana, joao, item)
    assert client.post(f"/v1/claims/{claim}/cancel", headers=joao.headers).status_code == 200

    body = get_report(client, admin)

    # a reserva desfeita (liberacao) não é devolução
    assert body["in_custody"] == 1
    assert body["returned"] == 0
    assert body["left"] == 0
    assert body["return_rate"] is None
    assert body["average_days_to_return"] is None


def test_time_to_return_after_a_cancelled_claim_still_runs_from_the_receipt(
    client, admin, maria, joao, beatriz, ana, point, places, clock
):
    item = register(client, maria, point, places["Biblioteca"])
    receive(client, ana, item, point)
    publish(client, ana, item)
    clock.current += timedelta(days=1)
    claim = claim_and_approve(client, ana, joao, item)
    clock.current += timedelta(days=1)
    assert client.post(f"/v1/claims/{claim}/cancel", headers=joao.headers).status_code == 200
    clock.current += timedelta(days=1)
    hand_over(client, ana, beatriz, item, point)

    body = get_report(client, admin)

    # os dias reservado para o João contam: o item ficou no ponto o tempo todo
    assert body["average_days_to_return"] == 3.0
    assert body["returned"] == 1


def test_average_days_to_return_is_the_mean_over_the_returned_items(
    client, admin, maria, joao, ana, point, places, clock
):
    library = places["Biblioteca"]
    early, late, later, waiting = (register(client, maria, point, library) for _ in range(4))
    receive(client, ana, early, point)
    clock.current += timedelta(days=1)
    for item in (late, later, waiting):
        receive(client, ana, item, point)
    clock.current += timedelta(days=1)
    # 2 dias, 1 dia e 1 dia; o waiting continua no ponto e fica fora da média
    for item in (early, late, later):
        give_back(client, ana, joao, item, point)

    body = get_report(client, admin)

    assert body["average_days_to_return"] == pytest.approx(4 / 3)
    assert body["returned"] == 3
    assert body["in_custody"] == 1


def test_item_given_back_at_the_receipt_instant_averages_zero_days(
    client, admin, maria, joao, ana, point, places, clock
):
    item = register(client, maria, point, places["Biblioteca"])
    receive(client, ana, item, point)
    give_back(client, ana, joao, item, point)  # o relógio não andou

    body = get_report(client, admin)

    # zero dias é uma média, não a falta dela
    assert body["average_days_to_return"] == 0.0
    assert body["return_rate"] == 1.0


# --- a taxa de devolução ---


def test_return_rate_counts_expired_and_disposed_items_as_not_returned(
    client, admin, maria, joao, ana, point, places, clock
):
    library = places["Biblioteca"]
    returned, expired, disposed, kept = (register(client, maria, point, library) for _ in range(4))
    for item in (returned, expired, disposed, kept):
        receive(client, ana, item, point)
    for item in (expired, disposed, kept):
        publish(client, ana, item)
    give_back(client, ana, joao, returned, point)
    set_status("items", expired, ItemStatus.EXPIRED)
    set_status("items", disposed, ItemStatus.DISPOSED)

    body = get_report(client, admin)

    assert body["returned"] == 1
    assert body["expired"] == 1
    assert body["disposed"] == 1
    assert body["left"] == 3
    assert body["in_custody"] == 1  # o kept; os outros três já saíram do ponto
    assert body["return_rate"] == pytest.approx(1 / 3)
    # saíram do ponto, mas continuam sendo achados da Biblioteca
    assert body["found_by_location"] == [{"location_id": library, "count": 4}]


def test_return_rate_is_zero_when_items_left_and_none_was_returned(
    client, admin, maria, ana, point, places, clock
):
    item = register(client, maria, point, places["Biblioteca"])
    receive(client, ana, item, point)
    publish(client, ana, item)
    set_status("items", item, ItemStatus.EXPIRED)

    body = get_report(client, admin)

    # um item saiu e não voltou: 0%, não "sem taxa"
    assert body["left"] == 1
    assert body["return_rate"] == 0.0
    assert body["average_days_to_return"] is None


def test_cancelled_item_leaves_no_trace_in_the_report(client, admin, maria, point, places):
    item = register(client, maria, point, places["Biblioteca"])
    set_status("items", item, ItemStatus.CANCELLED)

    assert get_report(client, admin) == EMPTY_REPORT


def test_registered_item_counts_only_as_found(client, admin, maria, point, places):
    library = places["Biblioteca"]
    register(client, maria, point, library)  # ainda não chegou ao balcão

    assert get_report(client, admin) == {
        **EMPTY_REPORT,
        "found_by_location": [{"location_id": library, "count": 1}],
    }


# --- os locais ---


def test_each_series_lists_only_its_own_locations_from_most_to_least(
    client, admin, maria, joao, point, places
):
    # a ordem esperada não é a do nome nem a do id
    for name, losses in (("Biblioteca", 1), ("Cantina", 3), ("Auditório", 2)):
        for _ in range(losses):
            report_loss(client, joao, places[name])
    register(client, maria, point, places["Bloco A"])

    body = get_report(client, admin)

    assert body["lost_by_location"] == [
        {"location_id": places["Cantina"], "count": 3},
        {"location_id": places["Auditório"], "count": 2},
        {"location_id": places["Biblioteca"], "count": 1},
    ]
    # o Bloco A só tem achado, e os locais sem nada ficam de fora das duas
    assert body["found_by_location"] == [{"location_id": places["Bloco A"], "count": 1}]


def test_locations_tied_in_a_series_keep_the_name_order(client, admin, maria, joao, point, places):
    # a Biblioteca tem o id menor e recebe tudo antes, mas o Auditório vem antes no nome
    library, auditorium = places["Biblioteca"], places["Auditório"]
    assert library < auditorium
    for location in (library, auditorium):
        report_loss(client, joao, location)
        register(client, maria, point, location)

    body = get_report(client, admin)

    tied = [{"location_id": auditorium, "count": 1}, {"location_id": library, "count": 1}]
    assert body["lost_by_location"] == tied
    assert body["found_by_location"] == tied


def test_closed_and_expired_lost_reports_still_count_as_losses(client, admin, joao, places, clock):
    where = places["Cantina"]
    closed = report_loss(client, joao, where)
    expired = report_loss(client, joao, where)
    report_loss(client, joao, where)
    response = client.patch(f"/v1/lost-reports/{closed}/close", headers=joao.headers)
    assert response.status_code == 200
    # RN33: ainda não há rota para o prazo do relato
    set_status("lost_reports", expired, LostReportStatus.EXPIRADO)

    body = get_report(client, admin)

    assert body["lost_by_location"] == [{"location_id": where, "count": 3}]


# --- contas apagadas ---


@pytest.mark.parametrize("who", ["maria", "joao", "ana"])
def test_report_keeps_the_items_when_an_account_is_deleted(
    client, admin, maria, joao, ana, point, places, clock, who
):
    # a Maria achou, o João retirou e a Ana recebeu e entregou
    accounts = {"maria": maria, "joao": joao, "ana": ana}
    library = places["Biblioteca"]
    returned = register(client, maria, point, library)
    kept = register(client, maria, point, library)
    receive(client, ana, returned, point)
    receive(client, ana, kept, point)
    clock.current += timedelta(days=2)
    give_back(client, ana, joao, returned, point)

    response = client.delete(f"/v1/users/{accounts[who].id}", headers=admin.headers)
    assert response.status_code == 204

    # o item fica (finder_id e actor_id viram NULL) e a reivindicação concluída some com o dono,
    # mas o status e o histórico do item continuam lá
    assert get_report(client, admin) == {
        **EMPTY_REPORT,
        "found_by_location": [{"location_id": library, "count": 2}],
        "in_custody": 1,
        "returned": 1,
        "left": 1,
        "return_rate": 1.0,
        "average_days_to_return": 2.0,
    }


def test_lost_reports_leave_the_report_with_the_owner_account(client, admin, joao, places):
    # risco conhecido em docs/arquitetura.md: o relato vai embora com a conta (CASCADE)
    report_loss(client, joao, places["Cantina"])

    response = client.delete(f"/v1/users/{joao.id}", headers=admin.headers)
    assert response.status_code == 204

    assert get_report(client, admin)["lost_by_location"] == []
