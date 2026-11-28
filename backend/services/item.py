from collections.abc import Callable, Sequence
from datetime import date

from domain.clock import Clock
from domain.custody import CustodyEvent
from domain.errors import (
    CategoryNotFound,
    CollectionPointNotFound,
    ColorNotFound,
    ItemNotFound,
    ItemNotInTransfer,
    LocationNotFound,
)
from domain.items import ItemStatus
from domain.permissions import (
    can_cancel_registration,
    can_dispose_items,
    can_operate_item,
    can_receive_items,
    can_transfer_items,
    can_triage_items,
    can_view_custody,
    can_write_questions,
    ensure,
    operates_every_point,
)
from models import CustodyRecord, Item, User
from repositories.unit_of_work import UnitOfWork


class ItemService:
    """Itens achados e transferência entre pontos. O achador vem do token, nunca do corpo, e as
    datas do histórico vêm do relógio injetável."""

    def __init__(
        self,
        uow: UnitOfWork,
        clock: Clock,
        on_item_available: Callable[[Item], None] | None = None,
    ):
        self._uow = uow
        self._clock = clock
        self._on_item_available = on_item_available

    def register(
        self,
        actor: User,
        category_id: int,
        location_id: int,
        color_id: int,
        collection_point_id: int,
        description: str,
        found_date: date,
    ) -> Item:
        item = self._new_item(
            actor,
            finder_id=actor.id,
            category_id=category_id,
            location_id=location_id,
            color_id=color_id,
            collection_point_id=collection_point_id,
            description=description,
            found_date=found_date,
        )
        # one commit: the item and its first line are saved together, or nothing is
        self._uow.commit()
        return item

    def register_at_counter(
        self,
        actor: User,
        category_id: int,
        location_id: int,
        color_id: int,
        collection_point_id: int,
        description: str,
        found_date: date,
    ) -> Item:
        """Fluxo 4.1, alternativa: alguém deixou o objeto no balcão sem se cadastrar. O atendente
        registra e recebe no mesmo commit, e o item nasce em triagem no ponto dele."""
        # checa o papel antes pra usuário comum não descobrir quais pontos existem (404)
        ensure(can_receive_items(actor))
        # RN41: só no balcão onde ele trabalha, porque é ali que o objeto está
        ensure(can_operate_item(actor, collection_point_id, self._point_ids(actor)))
        # sem achador: quem deixou o objeto não tem conta, e o atendente não pode ser o achador,
        # senão não escreveria as perguntas (can_write_questions, RN20)
        item = self._new_item(
            actor,
            finder_id=None,
            category_id=category_id,
            location_id=location_id,
            color_id=color_id,
            collection_point_id=collection_point_id,
            description=description,
            found_date=found_date,
        )
        # as duas linhas do histórico, registro e recebimento, saem com o atendente; o RN04 conta
        # os 60 dias pela de recebimento, como em qualquer item
        item.receive(collection_point_id, by=actor.id, at=self._clock.now())
        self._uow.commit()
        return item

    def receive(
        self, actor: User, item_id: int, collection_point_id: int, description: str | None = None
    ) -> Item:
        # RN41: the attendant works at the counter where the object is handed in; an admin anywhere
        ensure(can_operate_item(actor, collection_point_id, self._point_ids(actor)))
        if self._uow.collection_points.get(collection_point_id) is None:
            raise CollectionPointNotFound()
        item = self._lock_item(item_id)
        # RN02: the item moves to this point; a second receipt is an InvalidTransition (409)
        item.receive(collection_point_id, by=actor.id, at=self._clock.now())
        # RN51: after the arrow, so a refused receipt leaves the description as it was
        if description is not None:
            item.description = description
        self._uow.commit()
        return item

    def publish(self, actor: User, item_id: int, questions: Sequence[tuple[str, str]]) -> Item:
        # checa o papel antes pra usuário comum não travar a linha nem descobrir nada do item
        ensure(can_triage_items(actor))
        item = self._lock_item(item_id)
        # RN41 e RN20: do ponto onde o objeto está, e nunca o próprio achador
        ensure(
            can_write_questions(
                actor, item.finder_id, item.collection_point_id, self._point_ids(actor)
            )
        )
        # o model recusa o item fora da triagem (409) e as perguntas fora da regra (422)
        item.publish(questions, by=actor.id, at=self._clock.now())
        self._uow.commit()
        self._notify_available(item)
        return item

    def list_registered(self, actor: User) -> Sequence[Item]:
        # RN02: what is waiting for a counter, for the whole staff
        ensure(can_receive_items(actor))
        return self._uow.items.list_registered()

    def list_in_triage(self, actor: User) -> Sequence[Item]:
        # o que já está nos pontos de quem pediu e ainda espera as perguntas, menos o que ele
        # mesmo achou: o publish recusaria (can_write_questions)
        ensure(can_triage_items(actor))
        return self._uow.items.list_in_triage(self._staff_point_ids(actor), not_found_by=actor.id)

    def list_mine(self, actor: User) -> Sequence[Item]:
        # RN53: no ensure, everyone follows the items they registered; the actor comes from the
        # token, so nobody asks for someone else's
        return self._uow.items.list_by_finder(actor.id)

    def transfer(self, actor: User, item_id: int, transfer_to_id: int) -> Item:
        # checa o papel antes pra usuário comum não travar a linha nem descobrir nada do item
        ensure(can_transfer_items(actor))
        item = self._lock_item(item_id)
        # quem envia tem que trabalhar no ponto onde o item está
        ensure(can_operate_item(actor, item.collection_point_id, self._point_ids(actor)))
        if self._uow.collection_points.get(transfer_to_id) is None:
            raise CollectionPointNotFound()
        # o model recusa se não estiver na prateleira ou se for pro mesmo ponto
        item.transfer_to(transfer_to_id, by=actor.id, at=self._clock.now())
        self._uow.commit()
        return item

    def arrive(self, actor: User, item_id: int) -> Item:
        ensure(can_transfer_items(actor))
        item = self._lock_item(item_id)
        # antes da permissão, porque sem destino não tem ponto pra checar
        if item.transfer_to_id is None:
            raise ItemNotInTransfer()
        # quem confirma a chegada tem que trabalhar no destino
        ensure(can_operate_item(actor, item.transfer_to_id, self._point_ids(actor)))
        item.arrive(by=actor.id, at=self._clock.now())
        self._uow.commit()
        # the transferred item is available again
        self._notify_available(item)
        return item

    def list_in_transfer(self, actor: User) -> Sequence[Item]:
        ensure(can_transfer_items(actor))
        return self._uow.items.list_in_transfer(self._staff_point_ids(actor))

    def cancel(self, actor: User, item_id: int) -> Item:
        item = self._uow.items.get_for_update(item_id)
        # o item de outra pessoa dá 404, como na reivindicação: não revela o que ela registrou
        if item is None or not can_cancel_registration(actor, item.finder_id):
            raise ItemNotFound()
        # o model recusa (409) o item que já chegou ao balcão
        item.cancel(by=actor.id, at=self._clock.now())
        self._uow.commit()
        return item

    def dispose(self, actor: User, item_id: int) -> Item:
        # checa o papel antes pra usuário comum não travar a linha nem descobrir nada do item
        ensure(can_dispose_items(actor))
        item = self._lock_item(item_id)
        # RN41: só no ponto onde o objeto está, porque é dali que ele sai
        ensure(can_operate_item(actor, item.collection_point_id, self._point_ids(actor)))
        # o model recusa (409) o item que não expirou
        item.dispose(by=actor.id, at=self._clock.now())
        self._uow.commit()
        return item

    def list_expired(self, actor: User) -> Sequence[Item]:
        # a fila da destinação: os expirados dos pontos de quem pediu (o admin vê todos)
        ensure(can_dispose_items(actor))
        return self._uow.items.list_expired(self._staff_point_ids(actor))

    def history(self, actor: User, item_id: int) -> Sequence[CustodyRecord]:
        # RN53: only the staff sees the history
        ensure(can_view_custody(actor))
        if self._uow.items.get(item_id) is None:
            raise ItemNotFound()
        return self._uow.custody.list_by_item(item_id)

    def list_public(
        self,
        *,
        q: str | None,
        category_id: int | None,
        location_id: int | None,
        found_from: date | None,
        found_to: date | None,
    ) -> Sequence[Item]:
        # public: no ensure; read-only: no commit
        return self._uow.items.search_public(
            q=q,
            category_id=category_id,
            location_id=location_id,
            found_from=found_from,
            found_to=found_to,
        )

    def _new_item(
        self,
        actor: User,
        *,
        finder_id: int | None,
        category_id: int,
        location_id: int,
        color_id: int,
        collection_point_id: int,
        description: str,
        found_date: date,
    ) -> Item:
        """O item recém-registrado, com a linha de registro, já na sessão; o commit é de quem
        chama."""
        # look before pointing: a missing id is a 404, not a foreign key error (500)
        if self._uow.categories.get(category_id) is None:
            raise CategoryNotFound()
        if self._uow.locations.get(location_id) is None:
            raise LocationNotFound()
        if self._uow.colors.get(color_id) is None:
            raise ColorNotFound()
        if self._uow.collection_points.get(collection_point_id) is None:
            raise CollectionPointNotFound()
        item = Item(
            category_id=category_id,
            location_id=location_id,
            color_id=color_id,
            collection_point_id=collection_point_id,
            finder_id=finder_id,
            description=description,
            found_date=found_date,
            # o banco também põe registrado (server_default), mas só no INSERT; o receive do
            # registro no balcão lê o status antes disso
            status=ItemStatus.REGISTERED,
        )
        # RN42: the first line is the item's birth, not an arrow, so transition_to doesn't write it
        item.history = [
            CustodyRecord(
                event=CustodyEvent.REGISTRATION,
                collection_point_id=collection_point_id,
                actor_id=actor.id,
                at=self._clock.now(),
            )
        ]
        self._uow.items.add(item)
        return item

    def _lock_item(self, item_id: int) -> Item:
        # trava até o commit, então duas operações no mesmo item rodam em fila
        item = self._uow.items.get_for_update(item_id)
        if item is None:
            raise ItemNotFound()
        return item

    def _point_ids(self, actor: User) -> set[int]:
        return self._uow.collection_point_attendants.point_ids_of(actor.id)

    def _staff_point_ids(self, actor: User) -> set[int] | None:
        # None = todos os pontos (o admin)
        return None if operates_every_point(actor) else self._point_ids(actor)

    def _notify_available(self, item: Item) -> None:
        # RN30: after the commit, so a failing match never undoes the item
        if self._on_item_available is not None:
            self._on_item_available(item)
