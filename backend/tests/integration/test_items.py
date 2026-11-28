# transferência do item entre pontos e triagem, no model e no banco
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from domain.custody import CustodyEvent
from domain.errors import (
    InvalidTransition,
    ItemAlreadyAtThisPoint,
    ItemNotAvailable,
    ItemNotInTransfer,
)
from domain.items import ItemStatus
from models import Category, CollectionPoint, Color, Item, ItemQuestion, Location, User
from repositories.unit_of_work import UnitOfWork

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


@pytest.fixture
def uow(db):
    return UnitOfWork(db)


@pytest.fixture
def ana(db):
    """A atendente que move os itens."""
    user = User(name="Ana Lima", email="ana@example.com", password_hash="hash")
    db.add(user)
    db.flush()
    return user


def new_point(db, name: str) -> CollectionPoint:
    point = CollectionPoint(name=name)
    db.add(point)
    db.flush()
    return point


@pytest.fixture
def origin(db):
    return new_point(db, "Biblioteca")


@pytest.fixture
def destination(db):
    return new_point(db, "Restaurante")


def first_id(db, model) -> int:
    # categorias, locais e cores vêm das migrações
    return db.scalar(select(model.id).order_by(model.id).limit(1))


@pytest.fixture
def new_item(db, origin):
    """new_item(status="disponivel", point=origin) -> Item, direto nesse status."""

    def new_item(status: ItemStatus = ItemStatus.AVAILABLE, point=None) -> Item:
        item = Item(
            category_id=first_id(db, Category),
            location_id=first_id(db, Location),
            color_id=first_id(db, Color),
            collection_point_id=(point or origin).id,
            description="Garrafa azul com adesivo",
            found_date=date(2026, 11, 14),
            status=status,
            questions=[
                ItemQuestion(position=1, question="Cor?", answer="Azul"),
                ItemQuestion(position=2, question="Adesivo?", answer="Banda Queen"),
            ],
        )
        db.add(item)
        db.flush()
        return item

    return new_item


@pytest.fixture
def item(new_item):
    return new_item()


def put_in(item: Item, status: ItemStatus, destination: CollectionPoint) -> None:
    # direto no status (a caminho, o item precisa de destino por causa da constraint)
    item.status = status
    if status == ItemStatus.IN_TRANSFER:
        item.transfer_to_id = destination.id


# --- o model ---


def test_rn06_sending_and_arriving_write_one_line_at_each_end(db, item, ana, origin, destination):
    item.transfer_to(destination.id, by=ana.id, at=NOW)
    db.flush()
    assert (item.status, item.collection_point_id, item.transfer_to_id) == (
        ItemStatus.IN_TRANSFER,
        origin.id,
        destination.id,
    )

    item.arrive(by=ana.id, at=NOW + timedelta(hours=2))
    db.flush()

    assert (item.status, item.collection_point_id, item.transfer_to_id) == (
        ItemStatus.AVAILABLE,
        destination.id,
        None,
    )
    assert [(r.event, r.collection_point_id, r.at) for r in item.history] == [
        (CustodyEvent.TRANSFER_OUT, origin.id, NOW),
        (CustodyEvent.TRANSFER_IN, destination.id, NOW + timedelta(hours=2)),
    ]


@pytest.mark.parametrize(
    "status",
    [ItemStatus.REGISTERED, ItemStatus.IN_TRIAGE, ItemStatus.IN_TRANSFER, ItemStatus.RESERVED],
)
def test_rn05_only_an_item_on_the_shelf_is_sent(new_item, ana, destination, status):
    item = new_item()
    put_in(item, status, destination)

    with pytest.raises(ItemNotAvailable):
        item.transfer_to(destination.id, by=ana.id, at=NOW)
    assert item.history == []


def test_item_is_not_sent_to_the_point_it_is_at(item, ana, origin):
    with pytest.raises(ItemAlreadyAtThisPoint):
        item.transfer_to(origin.id, by=ana.id, at=NOW)
    assert (item.status, item.transfer_to_id) == (ItemStatus.AVAILABLE, None)


def test_item_not_on_its_way_does_not_arrive(item, ana, origin):
    with pytest.raises(ItemNotInTransfer):
        item.arrive(by=ana.id, at=NOW)
    assert item.collection_point_id == origin.id


@pytest.mark.parametrize(
    "status", [ItemStatus.IN_TRIAGE, ItemStatus.RESERVED, ItemStatus.IN_TRANSFER]
)
def test_rn02_only_a_registered_item_is_received(new_item, ana, destination, status):
    # o recebimento é só a primeira chegada; recusado, o item não muda de ponto
    item = new_item()
    put_in(item, status, destination)

    with pytest.raises(InvalidTransition):
        item.receive(destination.id, by=ana.id, at=NOW)
    assert item.history == []


# --- triagem ---


def test_rn20_triage_questions_are_saved_and_the_item_is_published(db, new_item, ana, origin):
    # o fixture já vem com as perguntas: um item registrado antes da triagem existir tinha as
    # do achador, e as do atendente tomam o lugar delas nas mesmas posições
    item = new_item(ItemStatus.IN_TRIAGE)

    item.publish(
        [("Cor da tampa?", "Preta"), ("Marca?", "Stanley"), ("Riscos?", "Sim")], by=ana.id, at=NOW
    )
    db.flush()
    db.expire_all()

    assert item.status == ItemStatus.AVAILABLE
    assert [(q.position, q.question, q.answer) for q in item.questions] == [
        (1, "Cor da tampa?", "Preta"),
        (2, "Marca?", "Stanley"),
        (3, "Riscos?", "Sim"),
    ]
    assert [(r.event, r.collection_point_id) for r in item.history] == [
        (CustodyEvent.PUBLICATION, origin.id)
    ]


def test_rn20_triage_drops_the_legacy_questions_past_the_new_ones(db, new_item, ana):
    # o achador escreveu 5 antes da triagem existir; o atendente escreve 2, e as posições 3 a 5
    # não podem sobrar, senão o reivindicante teria que responder 5
    item = new_item(ItemStatus.IN_TRIAGE)
    item.questions = [
        ItemQuestion(position=n, question=f"Antiga {n}?", answer="x") for n in range(1, 6)
    ]
    db.flush()

    item.publish([("Cor da tampa?", "Preta"), ("Marca?", "Stanley")], by=ana.id, at=NOW)
    db.flush()

    saved = db.execute(
        select(ItemQuestion.position, ItemQuestion.question)
        .where(ItemQuestion.item_id == item.id)
        .order_by(ItemQuestion.position)
    ).all()
    assert [tuple(row) for row in saved] == [(1, "Cor da tampa?"), (2, "Marca?")]


def test_list_in_triage_keeps_the_items_at_the_points(db, uow, new_item, origin, destination, ana):
    here = new_item(ItemStatus.IN_TRIAGE)
    there = new_item(ItemStatus.IN_TRIAGE, point=destination)
    new_item()  # já no mural: não está em triagem
    new_item(ItemStatus.REGISTERED)  # ainda não chegou ao balcão
    db.flush()

    assert [i.id for i in uow.items.list_in_triage({origin.id}, not_found_by=ana.id)] == [here.id]
    assert [i.id for i in uow.items.list_in_triage(None, not_found_by=ana.id)] == [
        here.id,
        there.id,
    ]
    assert uow.items.list_in_triage(set(), not_found_by=ana.id) == []


def test_list_in_triage_leaves_out_what_the_attendant_found(db, uow, new_item, ana):
    # RN20: a Ana não escreve as perguntas do que ela achou, então nem vê o item na fila
    hers = new_item(ItemStatus.IN_TRIAGE)
    hers.finder_id = ana.id
    # sem achador (a conta foi apagada): o finder_id NULL continua na fila
    orphan = new_item(ItemStatus.IN_TRIAGE)
    db.flush()

    assert [i.id for i in uow.items.list_in_triage(None, not_found_by=ana.id)] == [orphan.id]
    assert [i.id for i in uow.items.list_in_triage(None, not_found_by=ana.id + 1)] == [
        hers.id,
        orphan.id,
    ]


# --- items_transfer_to_id_check ---


def test_destination_only_while_in_transfer(db, item, destination):
    item.transfer_to_id = destination.id

    with pytest.raises(IntegrityError, match="items_transfer_to_id_check"):
        db.flush()
    db.rollback()


def test_item_in_transfer_always_has_a_destination(db, item):
    item.status = ItemStatus.IN_TRANSFER

    with pytest.raises(IntegrityError, match="items_transfer_to_id_check"):
        db.flush()
    db.rollback()


def test_destination_is_never_the_point_it_left(db, item, origin):
    item.status = ItemStatus.IN_TRANSFER
    item.transfer_to_id = origin.id

    with pytest.raises(IntegrityError, match="items_transfer_to_id_check"):
        db.flush()
    db.rollback()


# --- trava de linha do item (transferência, chegada, recebimento e aprovação em fila) ---


def test_item_get_for_update_selects_the_row_for_update(uow, item, sent_sql):
    uow.items.get_for_update(item.id)

    assert sent_sql[-1].rstrip().endswith("FOR UPDATE")


def test_rn05_item_get_for_update_reloads_a_row_changed_by_another_transaction(db, uow, item):
    # a transferência que esperou uma aprovação tem que ver "reservado" (item reservado não é
    # enviado), não a prateleira que tinha lido
    # lê do banco antes da mudança, senão um SELECT comum guardaria a cópia velha
    db.refresh(item)
    assert item.status == ItemStatus.AVAILABLE
    db.execute(text("UPDATE items SET status = 'reservado' WHERE id = :id"), {"id": item.id})

    locked = uow.items.get_for_update(item.id)

    assert locked is item
    assert locked.status == ItemStatus.RESERVED


# --- a lista dos itens a caminho ---


def test_list_in_transfer_keeps_the_items_leaving_or_heading_to_the_points(
    db, uow, new_item, ana, origin, destination
):
    third = new_point(db, "Ginásio")
    leaving = new_item()
    leaving.transfer_to(destination.id, by=ana.id, at=NOW)
    arriving = new_item(point=third)
    arriving.transfer_to(origin.id, by=ana.id, at=NOW)
    elsewhere = new_item(point=third)
    elsewhere.transfer_to(destination.id, by=ana.id, at=NOW)
    new_item()  # na prateleira da origem: não está a caminho
    db.flush()

    assert [i.id for i in uow.items.list_in_transfer({origin.id})] == [leaving.id, arriving.id]
    assert [i.id for i in uow.items.list_in_transfer(None)] == [
        leaving.id,
        arriving.id,
        elsewhere.id,
    ]
    assert uow.items.list_in_transfer(set()) == []
