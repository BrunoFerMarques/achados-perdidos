# prazos automáticos (RN03, RN04, RN44, RN33) e destinação, pela API, com o relógio falso
import os
from datetime import timedelta

import psycopg
import pytest

from domain.roles import Role

ADMIN = {"name": "Admin", "email": "admin@example.com", "password": "senha-do-admin"}
MARIA = {"name": "Maria Silva", "email": "maria@example.com", "password": "senha-forte"}
JOAO = {"name": "João Souza", "email": "joao@example.com", "password": "senha-forte"}
ANA = {"name": "Ana Lima", "email": "ana@example.com", "password": "senha-forte"}
CARLOS = {"name": "Carlos Reis", "email": "carlos@example.com", "password": "senha-forte"}

RUN = "/v1/deadlines/run"
QUESTIONS = [
    {"question": "Qual a cor da tampa?", "answer": "Azul"},
    {"question": "Tem algum adesivo? Qual?", "answer": "Banda Queen"},
]
NOTHING = {"cancelled_items": 0, "expired_items": 0, "expired_claims": 0, "expired_reports": 0}


@pytest.fixture
def admin(signup):
    return signup(ADMIN, Role.ADMIN)


@pytest.fixture
def maria(signup):
    """Acha os itens."""
    return signup(MARIA)


@pytest.fixture
def joao(signup):
    """Reivindica os itens e perde coisas."""
    return signup(JOAO)


def new_point(client, admin, name: str) -> int:
    response = client.post("/v1/collection-points", json={"name": name}, headers=admin.headers)
    return response.json()["id"]


def link(client, admin, point: int, account) -> None:
    client.post(
        f"/v1/collection-points/{point}/attendants",
        json={"user_id": account.id},
        headers=admin.headers,
    )


@pytest.fixture
def point(client, admin):
    return new_point(client, admin, "Biblioteca")


@pytest.fixture
def attendant(client, signup, admin, point):
    """A Ana trabalha em `point`."""
    account = signup(ANA, Role.ATENDENTE)
    link(client, admin, point, account)
    return account


@pytest.fixture
def body(client, point):
    def first(url: str) -> int:
        return client.get(url).json()[0]["id"]

    return {
        "category_id": first("/v1/categories"),
        "location_id": first("/v1/locations"),
        "color_id": first("/v1/colors"),
        "collection_point_id": point,
        "description": "Garrafa azul com adesivo",
        "found_date": "2026-11-14",
    }


@pytest.fixture
def registered(client, clock, maria, body):
    """O item da Maria, registrado agora e ainda não levado ao balcão."""
    return client.post("/v1/items", json=body, headers=maria.headers).json()["id"]


@pytest.fixture
def on_shelf(client, attendant, registered, point):
    """O mesmo item, recebido pela Ana e publicado no mural agora."""
    client.post(
        f"/v1/items/{registered}/receive",
        json={"collection_point_id": point},
        headers=attendant.headers,
    )
    client.post(
        f"/v1/items/{registered}/questions",
        json={"questions": QUESTIONS},
        headers=attendant.headers,
    )
    return registered


def claim(client, joao, item_id: int) -> int:
    answers = [q["answer"] for q in QUESTIONS]
    body = {"item_id": item_id, "answers": answers}
    return client.post("/v1/claims", json=body, headers=joao.headers).json()["id"]


@pytest.fixture
def approved(client, attendant, joao, on_shelf):
    """A reivindicação do João, aprovada agora pela Ana; o item fica reservado."""
    claim_id = claim(client, joao, on_shelf)
    client.post(f"/v1/claims/{claim_id}/approve", headers=attendant.headers)
    return claim_id


def run(client, account):
    return client.post(RUN, headers=account.headers)


def item_status(item_id: int) -> str:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        return conn.execute("SELECT status FROM items WHERE id = %s", (item_id,)).fetchone()[0]


def claim_status(claim_id: int) -> str:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        return conn.execute("SELECT status FROM claims WHERE id = %s", (claim_id,)).fetchone()[0]


def last_line(item_id: int) -> tuple[str, int | None]:
    # o evento e o responsável da linha mais nova do histórico
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        return conn.execute(
            "SELECT event, actor_id FROM custody_records WHERE item_id = %s "
            "ORDER BY id DESC LIMIT 1",
            (item_id,),
        ).fetchone()


# --- quem pode rodar na hora ---


def test_running_requires_login(client):
    assert client.post(RUN).status_code == 401


@pytest.mark.parametrize("role", [Role.USUARIO, Role.ATENDENTE])
def test_only_the_admin_runs_the_deadlines(client, signup, role):
    account = signup(CARLOS, role)

    assert run(client, account).status_code == 403


def test_nothing_due_changes_nothing(client, clock, admin, on_shelf, approved):
    response = run(client, admin)

    assert response.status_code == 200
    assert response.json() == NOTHING
    assert item_status(on_shelf) == "reservado"


# --- RN03: 7 dias para levar ao balcão ---


def test_rn03_item_not_handed_in_for_7_days_is_cancelled(client, clock, admin, registered):
    clock.current += timedelta(days=7)

    response = run(client, admin)

    assert response.json() == {**NOTHING, "cancelled_items": 1}
    assert item_status(registered) == "cancelado"
    # a linha do histórico sai sem responsável: foi o prazo, não uma pessoa
    assert last_line(registered) == ("cancelamento", None)


def test_rn03_one_day_early_is_not_cancelled(client, clock, admin, registered):
    clock.current += timedelta(days=6, hours=23)

    assert run(client, admin).json() == NOTHING
    assert item_status(registered) == "registrado"


def test_rn03_cancelled_item_can_no_longer_be_received(
    client, clock, admin, attendant, registered, point
):
    clock.current += timedelta(days=7)
    run(client, admin)

    response = client.post(
        f"/v1/items/{registered}/receive",
        json={"collection_point_id": point},
        headers=attendant.headers,
    )

    assert response.status_code == 409


def test_running_twice_changes_nothing_the_second_time(client, clock, admin, registered):
    clock.current += timedelta(days=7)
    run(client, admin)

    assert run(client, admin).json() == NOTHING


# --- RN04: 60 dias de guarda, contados do recebimento ---


def test_rn04_item_on_the_shelf_for_60_days_expires(client, clock, admin, on_shelf):
    clock.current += timedelta(days=60)

    response = run(client, admin)

    assert response.json() == {**NOTHING, "expired_items": 1}
    assert item_status(on_shelf) == "expirado"
    assert last_line(on_shelf) == ("expiracao", None)
    # e sai do mural
    assert on_shelf not in [i["id"] for i in client.get("/v1/items").json()]


def test_rn04_59_days_is_still_on_the_shelf(client, clock, admin, on_shelf):
    clock.current += timedelta(days=59)

    assert run(client, admin).json() == NOTHING
    assert item_status(on_shelf) == "disponivel"


def test_rn04_pending_claim_holds_the_item(client, clock, admin, joao, on_shelf):
    # o atendente ainda vai decidir se o João é o dono
    claim(client, joao, on_shelf)
    clock.current += timedelta(days=60)

    assert run(client, admin).json() == NOTHING
    assert item_status(on_shelf) == "disponivel"


def test_rn04_item_freed_in_this_run_only_expires_in_the_next(
    client, clock, admin, approved, on_shelf
):
    # recebido há 60 dias, mas estava reservado: o RN04 roda antes da liberação (RN44), então
    # nesta rodada o item só volta ao mural
    clock.current += timedelta(days=60)

    assert run(client, admin).json() == {**NOTHING, "expired_claims": 1}
    assert item_status(on_shelf) == "disponivel"
    # na próxima, ele já está na prateleira há 60 dias desde o recebimento
    assert run(client, admin).json() == {**NOTHING, "expired_items": 1}


# --- RN44: 5 dias para retirar ---


def test_rn44_approval_not_picked_up_in_5_days_expires_and_frees_the_item(
    client, clock, admin, approved, on_shelf
):
    clock.current += timedelta(days=5)

    response = run(client, admin)

    assert response.json() == {**NOTHING, "expired_claims": 1}
    assert claim_status(approved) == "expirada"
    assert item_status(on_shelf) == "disponivel"
    assert last_line(on_shelf) == ("liberacao", None)
    # de volta ao mural
    assert on_shelf in [i["id"] for i in client.get("/v1/items").json()]


def test_rn44_four_days_later_the_approval_still_holds(client, clock, admin, approved):
    clock.current += timedelta(days=4, hours=23)

    assert run(client, admin).json() == NOTHING
    assert claim_status(approved) == "aprovada"


def test_rn44_expired_approval_leaves_the_pickup_queue(client, clock, admin, attendant, approved):
    clock.current += timedelta(days=5)
    run(client, admin)

    response = client.get("/v1/claims/approved", headers=attendant.headers)

    assert response.json() == []


def test_rn30_freed_item_runs_the_match_again(client, clock, admin, signup, approved, body):
    # a Bia perdeu uma garrafa igual; quando o item volta ao mural, ela recebe o aviso
    bia = signup({"name": "Bia Costa", "email": "bia@example.com", "password": "senha-forte"})
    report = {
        "category_id": body["category_id"],
        "location_id": body["location_id"],
        "color_id": body["color_id"],
        "description": body["description"],
        "lost_date": body["found_date"],
    }
    client.post("/v1/lost-reports", json=report, headers=bia.headers)
    # o item estava reservado quando o relato foi criado, então ainda não houve aviso
    assert client.get("/v1/notifications", headers=bia.headers).json() == []
    clock.current += timedelta(days=5)

    run(client, admin)

    assert len(client.get("/v1/notifications", headers=bia.headers).json()) == 1


# --- RN33: relato de perda vale 60 dias ---


def lost_report(client, joao, body, created_days_ago: int, clock) -> int:
    report = {
        "category_id": body["category_id"],
        "location_id": body["location_id"],
        "color_id": body["color_id"],
        "description": "Carteira marrom",
        "lost_date": body["found_date"],
    }
    report_id = client.post("/v1/lost-reports", json=report, headers=joao.headers).json()["id"]
    # o created_at vem do relógio do banco, então o teste põe a data direto
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute(
            "UPDATE lost_reports SET created_at = %s WHERE id = %s",
            (clock.current - timedelta(days=created_days_ago), report_id),
        )
    return report_id


def report_status(client, joao, report_id: int) -> str:
    return client.get(f"/v1/lost-reports/{report_id}", headers=joao.headers).json()["status"]


def test_rn33_report_active_for_60_days_expires(client, clock, admin, joao, body):
    report_id = lost_report(client, joao, body, 60, clock)

    response = run(client, admin)

    assert response.json() == {**NOTHING, "expired_reports": 1}
    assert report_status(client, joao, report_id) == "expirado"


def test_rn33_report_59_days_old_is_still_active(client, clock, admin, joao, body):
    report_id = lost_report(client, joao, body, 59, clock)

    assert run(client, admin).json() == NOTHING
    assert report_status(client, joao, report_id) == "ativo"


# --- destinação ---


@pytest.fixture
def expired(client, clock, admin, on_shelf):
    """O item da Maria, 60 dias na prateleira e expirado pelo prazo."""
    clock.current += timedelta(days=60)
    run(client, admin)
    return on_shelf


def disposal_queue(client, account):
    return client.get("/v1/items/expired", headers=account.headers)


def dispose(client, account, item_id: int):
    return client.post(f"/v1/items/{item_id}/dispose", headers=account.headers)


def test_expired_item_is_in_the_disposal_queue(client, attendant, expired):
    assert [i["id"] for i in disposal_queue(client, attendant).json()] == [expired]


def test_disposal_queue_has_only_the_attendants_points(client, signup, admin, expired):
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, new_point(client, admin, "Restaurante"), carlos)

    assert disposal_queue(client, carlos).json() == []
    # o admin vê todos
    assert [i["id"] for i in disposal_queue(client, admin).json()] == [expired]


def test_attendant_disposes_the_expired_item(client, attendant, expired):
    response = dispose(client, attendant, expired)

    assert response.status_code == 200
    assert response.json()["status"] == "destinado"
    assert last_line(expired) == ("destinacao", attendant.id)
    assert disposal_queue(client, attendant).json() == []


def test_item_not_expired_cannot_be_disposed(client, attendant, on_shelf):
    assert dispose(client, attendant, on_shelf).status_code == 409


def test_rn41_attendant_of_another_point_cannot_dispose(client, signup, admin, expired):
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, new_point(client, admin, "Restaurante"), carlos)

    assert dispose(client, carlos, expired).status_code == 403
    assert item_status(expired) == "expirado"


def test_users_cannot_dispose_or_see_the_queue(client, maria, expired):
    assert dispose(client, maria, expired).status_code == 403
    assert disposal_queue(client, maria).status_code == 403


def test_unknown_item_is_404(client, attendant):
    assert dispose(client, attendant, 999).status_code == 404
