# scope section 5 (docs/diagrama.md): item lifecycle, RN01; what the public listing shows, RN52
from datetime import UTC, datetime
from itertools import product

import pytest

from domain.custody import CustodyEvent
from domain.errors import InvalidQuestions, InvalidTransition
from domain.items import (
    DOCUMENT_TEXT,
    DOCUMENTS_CATEGORY,
    PUBLIC_STATUSES,
    ItemStatus,
    accepts_claims,
    changes_documents_category,
    looks_like_documents,
    public_text,
    transition,
)
from models import Item

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)

ALLOWED = [
    (ItemStatus.REGISTERED, ItemStatus.IN_TRIAGE),  # received at the collection point
    (ItemStatus.IN_TRIAGE, ItemStatus.AVAILABLE),  # the attendant wrote the questions
    (ItemStatus.REGISTERED, ItemStatus.CANCELLED),  # cancelled before reaching a point
    (ItemStatus.AVAILABLE, ItemStatus.IN_TRANSFER),  # sent to another point
    (ItemStatus.AVAILABLE, ItemStatus.RESERVED),  # a claim was approved
    (ItemStatus.AVAILABLE, ItemStatus.EXPIRED),  # 60 days without an owner
    (ItemStatus.IN_TRANSFER, ItemStatus.AVAILABLE),  # arrived at the new point
    (ItemStatus.RESERVED, ItemStatus.AVAILABLE),  # pickup deadline passed
    (ItemStatus.RESERVED, ItemStatus.RETURNED),  # owner picked it up
    (ItemStatus.EXPIRED, ItemStatus.DISPOSED),  # donated or discarded
]
NOT_ALLOWED = [pair for pair in product(ItemStatus, repeat=2) if pair not in ALLOWED]


@pytest.mark.parametrize(("current", "target"), ALLOWED)
def test_allowed_transition_returns_the_new_status(current, target):
    assert transition(current, target) == target


@pytest.mark.parametrize(("current", "target"), NOT_ALLOWED)
def test_any_other_transition_raises(current, target):
    with pytest.raises(InvalidTransition):
        transition(current, target)


def test_transition_to_changes_the_status():
    # in memory, no database; plain text, the way the status comes from the database
    item = Item(status="registrado")

    item.transition_to(ItemStatus.IN_TRIAGE, by=1, at=NOW)

    assert item.status == ItemStatus.IN_TRIAGE


def test_transition_to_outside_the_diagram_keeps_the_status():
    item = Item(status=ItemStatus.RETURNED)

    # the example in scope section 15: a returned item never goes back
    with pytest.raises(InvalidTransition):
        item.transition_to(ItemStatus.AVAILABLE, by=1, at=NOW)

    assert item.status == ItemStatus.RETURNED
    # RN06: a change that didn't happen leaves no line in the history
    assert item.history == []


def test_rn06_transition_to_writes_one_line_at_the_items_point():
    item = Item(status=ItemStatus.AVAILABLE, collection_point_id=7)

    item.transition_to(ItemStatus.RESERVED, by=3, at=NOW)

    [record] = item.history
    assert (record.event, record.collection_point_id, record.actor_id, record.at) == (
        CustodyEvent.RESERVATION,
        7,
        3,
        NOW,
    )


def test_rn02_receive_moves_the_item_to_the_counters_point_before_the_line():
    # the finder chose point 7, but the object was handed in at point 9
    item = Item(status=ItemStatus.REGISTERED, collection_point_id=7)

    item.receive(9, by=3, at=NOW)

    assert item.status == ItemStatus.IN_TRIAGE
    assert item.collection_point_id == 9
    assert [(r.event, r.collection_point_id) for r in item.history] == [(CustodyEvent.RECEIPT, 9)]


# --- triagem: o atendente escreve as perguntas (RN20) ---

QUESTIONS = [("Qual a cor da tampa?", "Azul"), ("De que banda é o adesivo?", "Queen")]


def test_rn20_publish_numbers_the_questions_and_puts_the_item_on_the_listing():
    item = Item(status=ItemStatus.IN_TRIAGE, collection_point_id=9)

    item.publish(QUESTIONS, by=3, at=NOW)

    assert item.status == ItemStatus.AVAILABLE
    assert [(q.position, q.question, q.answer) for q in item.questions] == [
        (1, "Qual a cor da tampa?", "Azul"),
        (2, "De que banda é o adesivo?", "Queen"),
    ]
    [record] = item.history
    assert (record.event, record.collection_point_id, record.actor_id) == (
        CustodyEvent.PUBLICATION,
        9,
        3,
    )


@pytest.mark.parametrize("status", [s for s in ItemStatus if s != ItemStatus.IN_TRIAGE])
def test_only_an_item_in_triage_takes_questions(status):
    item = Item(status=status, collection_point_id=9)

    with pytest.raises(InvalidTransition):
        item.publish(QUESTIONS, by=3, at=NOW)

    # recusado, nada muda: nem as perguntas, nem o status, nem o histórico
    assert item.status == status
    assert item.questions == []
    assert item.history == []


@pytest.mark.parametrize(
    "questions",
    [
        QUESTIONS[:1],  # uma só
        QUESTIONS * 3,  # seis
        [("Tem adesivo?", "-"), QUESTIONS[0]],  # sem letra nem número: ficaria vazia
    ],
    ids=["one", "six", "punctuation-only-answer"],
)
def test_rn20_publish_refuses_questions_outside_the_rule(questions):
    # a API já barra pelo schema; o model garante a regra para qualquer outro caminho
    item = Item(status=ItemStatus.IN_TRIAGE, collection_point_id=9)

    with pytest.raises(InvalidQuestions):
        item.publish(questions, by=3, at=NOW)

    assert item.status == ItemStatus.IN_TRIAGE
    assert item.questions == []
    assert item.history == []


@pytest.mark.parametrize("count", [2, 5])
def test_rn20_publish_takes_2_to_5_questions(count):
    item = Item(status=ItemStatus.IN_TRIAGE, collection_point_id=9)

    item.publish([(f"Pergunta {n}?", f"Resposta {n}") for n in range(count)], by=3, at=NOW)

    assert len(item.questions) == count


@pytest.mark.parametrize(
    ("status", "accepts"),
    [
        (ItemStatus.REGISTERED, False),
        (ItemStatus.IN_TRIAGE, False),
        (ItemStatus.AVAILABLE, True),
        (ItemStatus.IN_TRANSFER, True),
        (ItemStatus.RESERVED, False),
        (ItemStatus.RETURNED, False),
        (ItemStatus.EXPIRED, False),
        (ItemStatus.DISPOSED, False),
        (ItemStatus.CANCELLED, False),
    ],
)
def test_only_items_on_a_shelf_or_on_their_way_accept_claims(status, accepts):
    # coluna "Aceita nova reivindicação" da tabela de status do item no escopo
    assert accepts_claims(status) is accepts


@pytest.mark.parametrize(
    ("status", "public"),
    [
        (ItemStatus.REGISTERED, False),
        (ItemStatus.IN_TRIAGE, False),
        (ItemStatus.AVAILABLE, True),
        (ItemStatus.IN_TRANSFER, True),
        (ItemStatus.RESERVED, False),
        (ItemStatus.RETURNED, False),
        (ItemStatus.EXPIRED, False),
        (ItemStatus.DISPOSED, False),
        (ItemStatus.CANCELLED, False),
    ],
)
def test_rn50_only_items_on_a_shelf_or_on_their_way_are_public(status, public):
    # coluna "Na listagem pública" da tabela de status do item no escopo
    assert (status in PUBLIC_STATUSES) is public


# RN52: a document's description has personal data; the listing shows a fixed text instead
def test_rn52_a_document_shows_only_the_fixed_text():
    assert public_text(DOCUMENTS_CATEGORY, "RG de João Silva") == DOCUMENT_TEXT


@pytest.mark.parametrize(
    ("name", "new_name", "active", "changes"),
    [
        (DOCUMENTS_CATEGORY, "Documentos pessoais", None, True),
        (DOCUMENTS_CATEGORY, None, False, True),
        (DOCUMENTS_CATEGORY, "RG", True, True),
        # o que mantém a categoria como está pode
        (DOCUMENTS_CATEGORY, DOCUMENTS_CATEGORY, None, False),
        (DOCUMENTS_CATEGORY, None, True, False),
        (DOCUMENTS_CATEGORY, None, None, False),
        # as outras categorias mudam à vontade
        ("Chaves", "Chaveiros", False, False),
    ],
)
def test_rn52_documents_category_is_not_renamed_nor_deactivated(name, new_name, active, changes):
    assert changes_documents_category(name, new_name, active) is changes


@pytest.mark.parametrize("new_name", ["documentos", "DOCUMENTOS", "Documentos "])
def test_rn52_a_rename_that_only_changes_case_or_spaces_still_changes_documents(new_name):
    # public_text compara o nome exato: com "documentos" a descrição já iria para o mural; os
    # espaços das pontas o schema tira antes de chegar aqui
    assert changes_documents_category(DOCUMENTS_CATEGORY, new_name, None) is True


@pytest.mark.parametrize(
    ("name", "looks"),
    [
        ("documentos", True),
        ("DOCUMENTOS", True),
        ("Documentos pessoais", True),
        ("Porta-documentos", True),
        ("Documentação", True),
        ("Chaves", False),
        ("RG e CNH", False),  # o nome não diz; aí é com o admin
    ],
)
def test_rn52_another_category_named_like_documents(name, looks):
    assert looks_like_documents(name) is looks


def test_rn52_renaming_another_category_to_documents_is_not_this_rule():
    # esta regra só guarda a Documentos que já existe; outra categoria com o mesmo nome quem
    # barra é o nome único
    assert changes_documents_category("Chaves", DOCUMENTS_CATEGORY, None) is False


def test_any_other_category_shows_its_own_description():
    # the other way out of the if: without this test, a rule hiding every description would pass
    assert public_text("Garrafas e copos", "Garrafa azul") == "Garrafa azul"
