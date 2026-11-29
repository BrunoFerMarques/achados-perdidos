# Etapa 05: registering a found item; the finder writes no questions
# Etapa 08: receiving it at a collection point (RN02, RN41) and its custody history (RN06, RN42)
# triagem: o atendente escreve as perguntas (RN20, RN23, RN41) e o item entra no mural
# Etapa 09: the public listing, its filters and what it never shows (RN50, RN52)
# Etapa 11: the staff's queue of registered items (RN02) and the description on receipt (RN51)
# Etapa 15: who was responsible in the history (RN42) and the finder's own items (RN53)
import os
from datetime import datetime, timedelta

import psycopg
import pytest

from domain.items import DOCUMENT_TEXT
from domain.roles import Role

ADMIN = {"name": "Admin", "email": "admin@example.com", "password": "senha-do-admin"}
MARIA = {"name": "Maria Silva", "email": "maria@example.com", "password": "senha-forte"}
JOAO = {"name": "João Souza", "email": "joao@example.com", "password": "senha-forte"}
ANA = {"name": "Ana Lima", "email": "ana@example.com", "password": "senha-forte"}
CARLOS = {"name": "Carlos Reis", "email": "carlos@example.com", "password": "senha-forte"}

URL = "/v1/items"


def questions(count: int) -> list[dict]:
    return [{"question": f"Pergunta {n}?", "answer": f"Resposta {n}"} for n in range(1, count + 1)]


def iso(at: datetime) -> str:
    # how the API writes a UTC time
    return at.isoformat().replace("+00:00", "Z")


@pytest.fixture
def admin(signup):
    return signup(ADMIN, Role.ADMIN)


@pytest.fixture
def maria(signup):
    """Finds the items."""
    return signup(MARIA)


def new_point(client, admin, name: str) -> int:
    response = client.post("/v1/collection-points", json={"name": name}, headers=admin.headers)
    return response.json()["id"]


def link(client, admin, point_id: int, account) -> None:
    client.post(
        f"/v1/collection-points/{point_id}/attendants",
        json={"user_id": account.id},
        headers=admin.headers,
    )


@pytest.fixture
def point(client, admin):
    return new_point(client, admin, "Biblioteca")


@pytest.fixture
def attendant(client, signup, admin, point):
    """An attendant who works at `point`."""
    account = signup(ANA, Role.ATENDENTE)
    link(client, admin, point, account)
    return account


@pytest.fixture
def new_item(client, point):
    """A valid body: the first category, location and color, at `point`."""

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
def item(client, maria, new_item):
    """Maria's item, registered at `point` and not received yet."""
    return client.post(URL, json=new_item, headers=maria.headers).json()["id"]


def receive(client, account, item_id: int, point_id: int):
    return client.post(
        f"{URL}/{item_id}/receive", json={"collection_point_id": point_id}, headers=account.headers
    )


def publish(client, account, item_id: int, count: int = 3):
    body = {"questions": questions(count)}
    return client.post(f"{URL}/{item_id}/questions", json=body, headers=account.headers)


def triage_queue(client, account):
    return client.get(f"{URL}/triage", headers=account.headers)


def history(client, account, item_id: int):
    return client.get(f"{URL}/{item_id}/history", headers=account.headers)


# --- registering ---


def test_register_item(client, maria, new_item):
    response = client.post(URL, json=new_item, headers=maria.headers)

    assert response.status_code == 201
    item = response.json()
    assert item["status"] == "registrado"
    assert item["finder_id"] == maria.id
    # RN53: o achador não vê as perguntas, quem escreve é o atendente
    assert "questions" not in item


def test_questions_sent_by_the_finder_are_ignored(client, maria, new_item):
    body = {**new_item, "questions": questions(2)}

    response = client.post(URL, json=body, headers=maria.headers)

    assert response.status_code == 201
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        saved = conn.execute(
            "SELECT count(*) FROM item_questions WHERE item_id = %s", (response.json()["id"],)
        ).fetchone()
    assert saved == (0,)


def test_requires_login(client, new_item):
    response = client.post(URL, json=new_item)

    assert response.status_code == 401


@pytest.mark.parametrize("field", ["category_id", "location_id", "color_id", "collection_point_id"])
def test_unknown_id_is_404(client, maria, new_item, field):
    response = client.post(URL, json={**new_item, field: 999}, headers=maria.headers)

    assert response.status_code == 404


def test_status_and_finder_in_body_are_ignored(client, maria, new_item):
    body = {**new_item, "status": "devolvido", "finder_id": 999}

    response = client.post(URL, json=body, headers=maria.headers)

    assert response.status_code == 201
    assert response.json()["status"] == "registrado"
    assert response.json()["finder_id"] == maria.id


# --- receiving ---


@pytest.mark.parametrize(
    ("method", "url"), [("POST", f"{URL}/1/receive"), ("GET", f"{URL}/1/history")]
)
def test_receive_and_history_require_login(client, method, url):
    response = client.request(method, url, json={"collection_point_id": 1})

    assert response.status_code == 401


def test_attendant_receives_an_item_at_their_point(client, attendant, item, point):
    response = receive(client, attendant, item, point)

    assert response.status_code == 200
    # no ponto, mas fora do mural até ter as perguntas
    assert response.json()["status"] == "em_triagem"
    assert response.json()["collection_point_id"] == point


def test_rn02_item_handed_in_at_another_point_belongs_to_that_point(
    client, signup, admin, item, point
):
    # Maria said she would leave it at the library, but handed it in at the restaurant
    restaurant = new_point(client, admin, "Restaurante")
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, restaurant, carlos)

    response = receive(client, carlos, item, restaurant)

    assert response.status_code == 200
    assert response.json()["collection_point_id"] == restaurant
    assert history(client, carlos, item).json()[-1]["collection_point_id"] == restaurant


def test_users_cannot_receive(client, maria, item, point):
    # not even the finder: receiving is the counter's job
    response = receive(client, maria, item, point)

    assert response.status_code == 403


def test_rn41_attendant_cannot_receive_at_a_point_they_dont_work_at(client, admin, attendant, item):
    restaurant = new_point(client, admin, "Restaurante")

    response = receive(client, attendant, item, restaurant)

    assert response.status_code == 403


def test_admin_receives_at_any_point(client, admin, item, point):
    # scope section 11: the admin operates every point without being linked to any
    response = receive(client, admin, item, point)

    assert response.status_code == 200


def test_receiving_an_unknown_item_is_404(client, attendant, point):
    response = receive(client, attendant, 999, point)

    assert response.status_code == 404


def test_receiving_at_an_unknown_point_is_404(client, admin, item):
    response = receive(client, admin, item, 999)

    assert response.status_code == 404


def test_receiving_twice_is_409_and_writes_nothing(client, attendant, item, point):
    receive(client, attendant, item, point)

    response = receive(client, attendant, item, point)

    assert response.status_code == 409
    assert len(history(client, attendant, item).json()) == 2


# RN51: the attendant may rewrite the public description when the object is handed in
def receive_with(client, account, item_id: int, point_id: int, description: str):
    body = {"collection_point_id": point_id, "description": description}
    return client.post(f"{URL}/{item_id}/receive", json=body, headers=account.headers)


def test_rn51_attendant_rewrites_the_description_on_receipt(client, attendant, item, point):
    response = receive_with(client, attendant, item, point, "  Garrafa azul  ")

    assert response.status_code == 200
    # stripped, like every text the API takes
    assert response.json()["description"] == "Garrafa azul"


def test_receipt_without_description_keeps_the_finders(client, attendant, item, point):
    response = receive(client, attendant, item, point)

    assert response.json()["description"] == "Garrafa azul com adesivo"


def test_blank_description_on_receipt_is_422_and_receives_nothing(client, attendant, item, point):
    response = receive_with(client, attendant, item, point, "   ")

    assert response.status_code == 422
    assert len(history(client, attendant, item).json()) == 1


def test_refused_receipt_keeps_the_description(client, attendant, item, point):
    receive(client, attendant, item, point)

    response = receive_with(client, attendant, item, point, "Outra descrição")

    assert response.status_code == 409
    assert triage_queue(client, attendant).json()[0]["description"] == "Garrafa azul com adesivo"


# --- registro no balcão (fluxo 4.1, alternativa) ---


def at_counter(client, account, body: dict):
    return client.post(f"{URL}/counter", json=body, headers=account.headers)


def test_attendant_registers_at_the_counter_and_the_item_is_in_triage(
    client, attendant, new_item, point
):
    response = at_counter(client, attendant, new_item)

    assert response.status_code == 201
    item = response.json()
    assert item["status"] == "em_triagem"
    assert item["collection_point_id"] == point
    # quem deixou o objeto não tem conta
    assert item["finder_id"] is None
    # já está na fila da triagem, e não na do recebimento
    assert [i["id"] for i in triage_queue(client, attendant).json()] == [item["id"]]
    assert client.get(f"{URL}/registered", headers=attendant.headers).json() == []


def test_counter_registration_writes_both_lines_with_the_attendant(
    client, attendant, new_item, point
):
    item_id = at_counter(client, attendant, new_item).json()["id"]

    lines = history(client, attendant, item_id).json()
    assert [(line["event"], line["actor_id"], line["collection_point_id"]) for line in lines] == [
        ("registro", attendant.id, point),
        ("recebimento", attendant.id, point),
    ]


def test_rn20_the_attendant_who_registered_writes_the_questions(client, attendant, new_item):
    # ele não é o achador, então a triagem é dele mesmo
    item_id = at_counter(client, attendant, new_item).json()["id"]

    response = publish(client, attendant, item_id)

    assert response.status_code == 200
    assert response.json()["status"] == "disponivel"


def test_rn41_only_at_a_counter_the_attendant_works_at(client, signup, admin, new_item):
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, new_point(client, admin, "Restaurante"), carlos)

    # o item é da Biblioteca, onde o Carlos não trabalha
    assert at_counter(client, carlos, new_item).status_code == 403


def test_admin_registers_at_any_counter(client, admin, new_item):
    assert at_counter(client, admin, new_item).status_code == 201


def test_users_cannot_register_at_the_counter(client, maria, new_item):
    assert at_counter(client, maria, new_item).status_code == 403


def test_counter_registration_requires_login(client, new_item):
    assert client.post(f"{URL}/counter", json=new_item).status_code == 401


@pytest.mark.parametrize("field", ["category_id", "location_id", "color_id", "collection_point_id"])
def test_counter_registration_unknown_id_is_404(client, admin, new_item, field):
    # o admin opera todos os pontos, então chega na conferência dos ids
    assert at_counter(client, admin, {**new_item, field: 999}).status_code == 404


def test_counter_item_has_no_finder_to_follow_it(client, attendant, new_item):
    at_counter(client, attendant, new_item)

    # o atendente não vira achador: Meus itens dele continua vazio
    assert mine(client, attendant).json() == []


# --- the staff's queue (RN02) ---


def registered(client, account):
    return client.get(f"{URL}/registered", headers=account.headers)


def test_registered_queue_requires_login(client):
    assert client.get(f"{URL}/registered").status_code == 401


def test_users_cannot_see_the_registered_queue(client, maria, item):
    # not even the finder: the queue is the counter's
    assert registered(client, maria).status_code == 403


def test_rn02_any_attendant_sees_items_registered_at_any_point(
    client, signup, admin, maria, new_item, item
):
    # Carlos works only at the restaurant, but Maria may hand the library's item in there
    restaurant = new_point(client, admin, "Restaurante")
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, restaurant, carlos)
    other = client.post(URL, json=new_item, headers=maria.headers).json()["id"]

    response = registered(client, carlos)

    assert response.status_code == 200
    # oldest first, with the raw description the attendant may rewrite
    assert [i["id"] for i in response.json()] == [item, other]
    assert response.json()[0]["description"] == "Garrafa azul com adesivo"


def test_received_item_leaves_the_registered_queue(client, attendant, item, point):
    receive(client, attendant, item, point)

    assert registered(client, attendant).json() == []


# --- triagem: as perguntas de verificação (RN20) ---


def questions_for_claimant(client, account, item_id: int):
    return client.get(f"/v1/claims/items/{item_id}/questions", headers=account.headers)


@pytest.fixture
def received(client, attendant, item, point):
    """O item da Maria, recebido pela Ana em `point` e esperando as perguntas."""
    receive(client, attendant, item, point)
    return item


@pytest.mark.parametrize(
    ("method", "url"), [("POST", f"{URL}/1/questions"), ("GET", f"{URL}/triage")]
)
def test_triage_requires_login(client, method, url):
    response = client.request(method, url, json={"questions": questions(2)})

    assert response.status_code == 401


def test_rn20_attendant_writes_the_questions_and_the_item_goes_on_the_wall(
    client, attendant, received
):
    response = publish(client, attendant, received)

    assert response.status_code == 200
    assert response.json()["status"] == "disponivel"
    assert listed(client) == [received]


def test_rn20_claimant_gets_the_questions_in_the_order_they_were_written(
    client, signup, attendant, received
):
    publish(client, attendant, received)

    response = questions_for_claimant(client, signup(JOAO), received)

    assert response.json() == [
        {"position": 1, "question": "Pergunta 1?"},
        {"position": 2, "question": "Pergunta 2?"},
        {"position": 3, "question": "Pergunta 3?"},
    ]


# RN20: from 2 to 5 questions; the limits are what prove the rule
@pytest.mark.parametrize(("count", "status"), [(1, 422), (2, 200), (5, 200), (6, 422)])
def test_rn20_question_limits(client, attendant, received, count, status):
    response = publish(client, attendant, received, count)

    assert response.status_code == status


def test_rn20_blank_question_is_422(client, attendant, received):
    body = {"questions": [{"question": "  ", "answer": "Azul"}, *questions(1)]}

    response = client.post(f"{URL}/{received}/questions", json=body, headers=attendant.headers)

    assert response.status_code == 422


# RN23: the expected answers never leave the API
def test_rn23_answers_are_not_returned(client, attendant, received):
    response = publish(client, attendant, received)

    assert response.status_code == 200
    assert "Resposta" not in response.text


def test_users_cannot_write_the_questions(client, maria, received):
    # nem o achador: as perguntas são do atendente
    assert publish(client, maria, received).status_code == 403


def test_rn41_attendant_of_another_point_cannot_write_the_questions(
    client, signup, admin, received
):
    restaurant = new_point(client, admin, "Restaurante")
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, restaurant, carlos)

    assert publish(client, carlos, received).status_code == 403


def test_admin_writes_the_questions_at_any_point(client, admin, received):
    assert publish(client, admin, received).status_code == 200


def test_rn20_finder_who_became_an_attendant_cannot_write_their_items_questions(
    client, admin, maria, received, point
):
    # a Maria achou o item e depois virou atendente do ponto onde ele está
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("UPDATE users SET role = %s WHERE id = %s", (Role.ATENDENTE, maria.id))
    link(client, admin, point, maria)

    response = publish(client, maria, received)

    assert response.status_code == 403
    assert triage_queue(client, admin).json()[0]["id"] == received
    # e o item nem aparece na fila dela, para ela não escrever perguntas que seriam recusadas
    assert triage_queue(client, maria).json() == []


@pytest.mark.parametrize("answer", ["-", "?!", "..."])
def test_rn20_answer_with_no_letters_or_digits_is_422(client, attendant, received, answer):
    # normalizada, ficaria vazia, e uma resposta em branco acertaria
    body = {"questions": [{"question": "Tem adesivo?", "answer": answer}, *questions(1)]}

    response = client.post(f"{URL}/{received}/questions", json=body, headers=attendant.headers)

    assert response.status_code == 422
    assert triage_queue(client, attendant).json()[0]["id"] == received


def test_questions_for_an_unknown_item_is_404(client, attendant):
    assert publish(client, attendant, 999).status_code == 404


def test_questions_before_the_receipt_is_409(client, attendant, item):
    # o objeto ainda não chegou ao balcão
    response = publish(client, attendant, item)

    assert response.status_code == 409
    assert len(history(client, attendant, item).json()) == 1


def test_questions_twice_is_409_and_keeps_the_first_ones(client, signup, attendant, received):
    publish(client, attendant, received, 2)

    response = publish(client, attendant, received, 5)

    assert response.status_code == 409
    assert len(questions_for_claimant(client, signup(JOAO), received).json()) == 2
    assert len(history(client, attendant, received).json()) == 3


def test_rn42_publishing_writes_publicacao_in_the_history(
    client, clock, attendant, received, point
):
    clock.current += timedelta(hours=1)
    publish(client, attendant, received)

    response = history(client, attendant, received)

    assert [line["event"] for line in response.json()] == ["registro", "recebimento", "publicacao"]
    assert response.json()[-1] == {
        "event": "publicacao",
        "collection_point_id": point,
        "actor_id": attendant.id,
        "actor_name": "Ana Lima",
        "at": iso(clock.now()),
    }


def test_users_cannot_see_the_triage_queue(client, maria, received):
    assert triage_queue(client, maria).status_code == 403


def test_triage_queue_has_the_items_received_at_the_attendants_points(
    client, signup, admin, maria, new_item, attendant, received
):
    # o Carlos recebeu outro item no restaurante; a Ana não vê, porque não trabalha lá
    restaurant = new_point(client, admin, "Restaurante")
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, restaurant, carlos)
    other = client.post(URL, json=new_item, headers=maria.headers).json()["id"]
    receive(client, carlos, other, restaurant)

    assert [i["id"] for i in triage_queue(client, attendant).json()] == [received]
    assert [i["id"] for i in triage_queue(client, carlos).json()] == [other]
    # o admin vê todos, dos mais antigos aos mais novos
    assert [i["id"] for i in triage_queue(client, admin).json()] == [received, other]


def test_published_item_leaves_the_triage_queue(client, attendant, received):
    publish(client, attendant, received)

    assert triage_queue(client, attendant).json() == []


# --- triagem: borders, permissions and privacy ---

# everything ItemOut has; no questions (RN53) and no destination (only ItemTransferOut has it)
ITEM_OUT_FIELDS = {
    "id",
    "category_id",
    "location_id",
    "color_id",
    "collection_point_id",
    "finder_id",
    "description",
    "found_date",
    "status",
    "created_at",
}


def post_questions(client, account, item_id, body: dict):
    return client.post(f"{URL}/{item_id}/questions", json=body, headers=account.headers)


def test_rn23_publishing_returns_the_item_without_its_questions(client, attendant, received, point):
    response = publish(client, attendant, received)

    body = response.json()
    assert set(body) == ITEM_OUT_FIELDS
    assert (body["id"], body["status"], body["collection_point_id"]) == (
        received,
        "disponivel",
        point,
    )


def test_users_get_403_not_404_for_questions_on_an_unknown_item(client, maria):
    # the role is checked before the item is looked up
    response = publish(client, maria, 999)

    assert response.status_code == 403
    assert response.json() == {"detail": "Sem permissão para esta operação"}


def test_questions_for_an_invalid_item_id_is_422(client, attendant):
    response = post_questions(client, attendant, "abc", {"questions": questions(2)})

    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"questions": []},
        {"questions": [{"question": "Cor?"}, {"question": "Marca?"}]},
    ],
)
def test_questions_body_without_questions_or_answers_is_422(client, attendant, received, body):
    response = post_questions(client, attendant, received, body)

    assert response.status_code == 422


@pytest.mark.parametrize("blank", ["", "   "])
def test_rn20_blank_answer_is_422_and_keeps_the_item_in_triage(client, attendant, received, blank):
    body = {"questions": [{"question": "Cor?", "answer": blank}, *questions(1)]}

    response = post_questions(client, attendant, received, body)

    assert response.status_code == 422
    assert [i["id"] for i in triage_queue(client, attendant).json()] == [received]


# both texts take up to 500 characters; the limit and one past it
@pytest.mark.parametrize("field", ["question", "answer"])
@pytest.mark.parametrize(("length", "status"), [(500, 200), (501, 422)])
def test_rn20_question_and_answer_take_up_to_500_characters(
    client, attendant, received, field, length, status
):
    first = {"question": "Cor?", "answer": "Azul", field: "x" * length}

    response = post_questions(client, attendant, received, {"questions": [first, *questions(1)]})

    assert response.status_code == status


def test_rn20_questions_are_saved_without_surrounding_spaces(client, signup, attendant, received):
    body = {"questions": [{"question": "  Cor da tampa?  ", "answer": " Azul "}, *questions(1)]}
    post_questions(client, attendant, received, body)

    response = questions_for_claimant(client, signup(JOAO), received)

    assert response.json()[0] == {"position": 1, "question": "Cor da tampa?"}


def test_rn41_refused_questions_leave_the_item_in_triage(
    client, signup, admin, attendant, received
):
    restaurant = new_point(client, admin, "Restaurante")
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, restaurant, carlos)

    response = publish(client, carlos, received)

    assert response.status_code == 403
    assert [i["id"] for i in triage_queue(client, attendant).json()] == [received]
    assert [line["event"] for line in history(client, attendant, received).json()] == [
        "registro",
        "recebimento",
    ]
    assert listed(client) == []


def test_rn41_questions_belong_to_the_point_where_the_item_was_received(
    client, signup, admin, maria, new_item, attendant
):
    # RN02: Maria chose Ana's point, but handed the object in at the restaurant
    restaurant = new_point(client, admin, "Restaurante")
    carlos = signup(CARLOS, Role.ATENDENTE)
    link(client, admin, restaurant, carlos)
    item_id = client.post(URL, json=new_item, headers=maria.headers).json()["id"]
    receive(client, carlos, item_id, restaurant)

    assert publish(client, attendant, item_id).status_code == 403
    assert publish(client, carlos, item_id).status_code == 200


def test_rn42_publication_by_the_admin_is_signed_by_the_admin(
    client, admin, attendant, received, point
):
    publish(client, admin, received)

    last = history(client, attendant, received).json()[-1]
    assert (last["event"], last["actor_id"], last["collection_point_id"]) == (
        "publicacao",
        admin.id,
        point,
    )


def test_rn40_attendant_of_two_points_triages_at_both(
    client, admin, maria, new_item, attendant, received
):
    restaurant = new_point(client, admin, "Restaurante")
    link(client, admin, restaurant, attendant)
    other = client.post(URL, json=new_item, headers=maria.headers).json()["id"]
    receive(client, attendant, other, restaurant)

    assert [i["id"] for i in triage_queue(client, attendant).json()] == [received, other]
    assert publish(client, attendant, other).status_code == 200


def test_attendant_without_points_has_an_empty_triage_queue(client, signup, received):
    carlos = signup(CARLOS, Role.ATENDENTE)

    response = triage_queue(client, carlos)

    assert response.status_code == 200
    assert response.json() == []


def test_item_not_received_is_not_in_the_triage_queue(client, admin, item):
    # still with the finder, not with a counter
    response = triage_queue(client, admin)

    assert response.status_code == 200
    assert response.json() == []


def test_triage_queue_shows_the_item_without_questions(client, attendant, received, point):
    [queued] = triage_queue(client, attendant).json()

    assert set(queued) == ITEM_OUT_FIELDS
    assert (queued["id"], queued["status"], queued["collection_point_id"]) == (
        received,
        "em_triagem",
        point,
    )


# an item in triage has no questions yet, so it takes no claim (scope §5, "Aceita reivindicação")
def test_item_in_triage_has_no_claim_form(client, signup, clock, received):
    response = questions_for_claimant(client, signup(JOAO), received)

    assert response.status_code == 409
    assert response.json() == {"detail": "Este item não aceita reivindicações"}


def test_item_in_triage_takes_no_claim(client, signup, clock, received):
    joao = signup(JOAO)
    body = {"item_id": received, "answers": ["Resposta 1", "Resposta 2"]}

    response = client.post("/v1/claims", json=body, headers=joao.headers)

    assert response.status_code == 409
    assert response.json() == {"detail": "Este item não aceita reivindicações"}
    assert client.get("/v1/claims/me", headers=joao.headers).json() == []


# --- the custody history ---


def test_rn42_history_has_the_registration_and_then_the_receipt(
    client, clock, maria, attendant, item, point
):
    registered_at = clock.now()
    clock.current += timedelta(hours=1)
    receive(client, attendant, item, point)

    response = history(client, attendant, item)

    assert response.status_code == 200
    assert response.json() == [
        {
            "event": "registro",
            "collection_point_id": point,
            "actor_id": maria.id,
            "actor_name": "Maria Silva",
            "at": iso(registered_at),
        },
        {
            "event": "recebimento",
            "collection_point_id": point,
            "actor_id": attendant.id,
            "actor_name": "Ana Lima",
            "at": iso(clock.now()),
        },
    ]


def test_rn06_approving_and_cancelling_a_claim_write_reserva_and_liberacao(
    client, clock, signup, attendant, item, point
):
    joao = signup(JOAO)
    receive(client, attendant, item, point)
    publish(client, attendant, item)
    answers = ["Resposta 1", "Resposta 2", "Resposta 3"]
    claim = client.post(
        "/v1/claims", json={"item_id": item, "answers": answers}, headers=joao.headers
    ).json()
    client.post(f"/v1/claims/{claim['id']}/approve", headers=attendant.headers)
    client.post(f"/v1/claims/{claim['id']}/cancel", headers=joao.headers)

    lines = history(client, attendant, item).json()

    assert [line["event"] for line in lines] == [
        "registro",
        "recebimento",
        "publicacao",
        "reserva",
        "liberacao",
    ]
    # each line says who acted: the attendant approved, João cancelled
    assert [line["actor_id"] for line in lines[3:]] == [attendant.id, joao.id]


def test_rn43_deleting_the_account_keeps_the_line_without_the_name(client, admin, maria, item):
    client.delete(f"/v1/users/{maria.id}", headers=maria.headers)

    [line] = history(client, admin, item).json()

    assert line["event"] == "registro"
    assert line["actor_id"] is None
    assert line["actor_name"] is None


def test_rn53_finder_cannot_see_the_history(client, maria, item):
    response = history(client, maria, item)

    assert response.status_code == 403


def test_admin_sees_the_history(client, admin, item):
    response = history(client, admin, item)

    assert response.status_code == 200
    assert [line["event"] for line in response.json()] == ["registro"]


def test_history_of_an_unknown_item_is_404(client, admin):
    response = history(client, admin, 999)

    assert response.status_code == 404


# --- the finder's own items (RN53) ---


def mine(client, account):
    return client.get(f"{URL}/mine", headers=account.headers)


def test_my_items_require_login(client):
    assert client.get(f"{URL}/mine").status_code == 401


def test_rn53_my_items_lists_only_mine_newest_first(client, signup, maria, new_item):
    joao = signup(JOAO)
    first = client.post(URL, json=new_item, headers=maria.headers).json()
    client.post(URL, json=new_item, headers=joao.headers)
    second = client.post(URL, json=new_item, headers=maria.headers).json()

    response = mine(client, maria)

    assert response.status_code == 200
    assert [found["id"] for found in response.json()] == [second["id"], first["id"]]


def test_rn53_finder_follows_the_status(client, maria, attendant, item, point):
    assert mine(client, maria).json()[0]["status"] == "registrado"

    receive(client, attendant, item, point)

    assert mine(client, maria).json()[0]["status"] == "em_triagem"

    publish(client, attendant, item)

    assert mine(client, maria).json()[0]["status"] == "disponivel"


def test_rn53_finder_never_sees_who_claimed_the_item(client, signup, maria, attendant, item, point):
    joao = signup(JOAO)
    receive(client, attendant, item, point)
    publish(client, attendant, item)
    answers = ["Resposta 1", "Resposta 2", "Resposta 3"]
    claim = client.post(
        "/v1/claims", json={"item_id": item, "answers": answers}, headers=joao.headers
    ).json()
    client.post(f"/v1/claims/{claim['id']}/approve", headers=attendant.headers)

    response = mine(client, maria)

    [found] = response.json()
    assert found["status"] == "reservado"
    # the same fields as when Maria registered it, and nothing about João
    assert set(found) == {
        "id",
        "category_id",
        "location_id",
        "color_id",
        "collection_point_id",
        "finder_id",
        "description",
        "found_date",
        "status",
        "created_at",
    }
    assert "João" not in response.text
    # nem as perguntas que o atendente escreveu (RN20)
    assert "Pergunta" not in response.text


# --- o achador cancela o registro (RN01) ---


def cancel(client, account, item_id: int):
    return client.post(f"{URL}/{item_id}/cancel", headers=account.headers)


def test_finder_cancels_an_item_not_handed_in(client, maria, item):
    response = cancel(client, maria, item)

    assert response.status_code == 200
    assert response.json()["status"] == "cancelado"
    assert mine(client, maria).json()[0]["status"] == "cancelado"


def test_cancelled_item_leaves_the_receipt_queue_and_cannot_be_received(
    client, maria, attendant, item, point
):
    cancel(client, maria, item)

    assert client.get(f"{URL}/registered", headers=attendant.headers).json() == []
    assert receive(client, attendant, item, point).status_code == 409


def test_cancelling_writes_the_line_with_the_finder(client, admin, maria, item):
    cancel(client, maria, item)

    last = history(client, admin, item).json()[-1]
    assert (last["event"], last["actor_id"]) == ("cancelamento", maria.id)


def test_item_at_a_counter_can_no_longer_be_cancelled(client, maria, attendant, item, point):
    # o objeto já está com o ponto de coleta
    receive(client, attendant, item, point)

    assert cancel(client, maria, item).status_code == 409


def test_cancelling_twice_is_409(client, maria, item):
    cancel(client, maria, item)

    assert cancel(client, maria, item).status_code == 409


def test_someone_elses_item_is_404(client, signup, item):
    # não revela o que outra pessoa registrou
    joao = signup(JOAO)

    assert cancel(client, joao, item).status_code == 404


def test_not_even_the_staff_cancels_someone_elses_registration(client, admin, attendant, item):
    assert cancel(client, admin, item).status_code == 404
    assert cancel(client, attendant, item).status_code == 404


def test_cancel_requires_login(client, item):
    assert client.post(f"{URL}/{item}/cancel").status_code == 401


def test_unknown_item_cannot_be_cancelled(client, maria):
    assert cancel(client, maria, 999).status_code == 404


# --- the public listing ---


def category_id(client, name: str) -> int:
    for category in client.get("/v1/categories").json():
        if category["name"] == name:
            return category["id"]
    raise AssertionError(f"no category named {name}")


def on_shelf(client, maria, attendant, point, body: dict) -> int:
    """Registers the item, receives it and writes its questions, so it is on the public
    listing."""
    item_id = client.post(URL, json=body, headers=maria.headers).json()["id"]
    receive(client, attendant, item_id, point)
    publish(client, attendant, item_id)
    return item_id


def listed(client, **params) -> list[int]:
    # no headers: the listing is asked for the way anyone would
    response = client.get(URL, params=params)
    assert response.status_code == 200
    return [found["id"] for found in response.json()]


# RN50: only what is at a collection point, with its questions, is public
def test_rn50_item_not_received_is_not_listed(client, item):
    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == []


def test_rn50_item_in_triage_is_not_listed(client, received):
    assert listed(client) == []


def test_rn50_published_item_is_listed_without_private_fields(client, attendant, item, point):
    # the pair of the tests above: without it, a route that always answers [] would pass
    receive(client, attendant, item, point)
    publish(client, attendant, item)

    response = client.get(URL)

    [found] = response.json()
    assert found["id"] == item
    assert found["public_description"] == "Garrafa azul com adesivo"
    for private in ("questions", "finder_id", "description", "status", "created_at"):
        assert private not in found


def test_listing_shows_the_newest_first(client, maria, attendant, point, new_item):
    older = on_shelf(client, maria, attendant, point, {**new_item, "found_date": "2026-11-10"})
    newer = on_shelf(client, maria, attendant, point, {**new_item, "found_date": "2026-11-14"})

    assert listed(client) == [newer, older]


def test_filter_by_category(client, maria, attendant, point, new_item):
    bottle = on_shelf(client, maria, attendant, point, new_item)
    backpack = on_shelf(
        client,
        maria,
        attendant,
        point,
        {**new_item, "category_id": category_id(client, "Mochilas")},
    )

    assert listed(client, category_id=new_item["category_id"]) == [bottle]
    assert listed(client, category_id=category_id(client, "Mochilas")) == [backpack]


def test_filter_by_location(client, maria, attendant, point, new_item):
    second_location = client.get("/v1/locations").json()[1]["id"]
    here = on_shelf(client, maria, attendant, point, new_item)
    there = on_shelf(client, maria, attendant, point, {**new_item, "location_id": second_location})

    assert listed(client, location_id=new_item["location_id"]) == [here]
    assert listed(client, location_id=second_location) == [there]


def test_filter_by_dates_includes_both_ends(client, maria, attendant, point, new_item):
    older = on_shelf(client, maria, attendant, point, {**new_item, "found_date": "2026-11-10"})
    newer = on_shelf(client, maria, attendant, point, {**new_item, "found_date": "2026-11-14"})

    assert listed(client, found_from="2026-11-14") == [newer]
    assert listed(client, found_to="2026-11-10") == [older]
    assert listed(client, found_from="2026-11-11", found_to="2026-11-13") == []


def test_invalid_date_is_422(client):
    response = client.get(URL, params={"found_from": "ontem"})

    assert response.status_code == 422


def test_search_ignores_case(client, maria, attendant, point, new_item):
    bottle = on_shelf(client, maria, attendant, point, new_item)
    on_shelf(client, maria, attendant, point, {**new_item, "description": "Mochila cinza"})

    assert listed(client, q="garrafa") == [bottle]


# RN52: a document is listed, but never with its description
def test_rn52_a_document_is_listed_with_the_fixed_text(client, maria, attendant, point, new_item):
    body = {
        **new_item,
        "category_id": category_id(client, "Documentos"),
        "description": "RG de João Silva",
    }
    on_shelf(client, maria, attendant, point, body)

    response = client.get(URL)

    assert response.json()[0]["public_description"] == DOCUMENT_TEXT
    assert "João Silva" not in response.text


def test_rn52_search_does_not_find_a_document_by_the_name_in_it(
    client, maria, attendant, point, new_item
):
    documents = category_id(client, "Documentos")
    body = {**new_item, "category_id": documents, "description": "RG de João Silva"}
    document = on_shelf(client, maria, attendant, point, body)

    # finding it would confirm that someone named Silva lost a document
    assert listed(client, q="Silva") == []
    # it is still on the listing, through the category filter
    assert listed(client, category_id=documents) == [document]
