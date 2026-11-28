from datetime import date

from fastapi import APIRouter

from dependencies import CurrentUserDep, ItemServiceDep
from schemas.custody import CustodyRecordOut
from schemas.item import (
    ItemCreate,
    ItemOut,
    ItemPublicOut,
    ItemTransferOut,
    ReceiveIn,
    TransferIn,
    TriageIn,
)

router = APIRouter(prefix="/v1/items", tags=["items"])


@router.get("", response_model=list[ItemPublicOut])
def list_items(
    items: ItemServiceDep,
    q: str | None = None,
    category_id: int | None = None,
    location_id: int | None = None,
    found_from: date | None = None,
    found_to: date | None = None,
):
    # public (RN50): no current_user; every filter is optional and comes in the query string
    return items.list_public(
        q=q,
        category_id=category_id,
        location_id=location_id,
        found_from=found_from,
        found_to=found_to,
    )


@router.post("", status_code=201, response_model=ItemOut)
def register_item(payload: ItemCreate, current_user: CurrentUserDep, items: ItemServiceDep):
    # any logged-in user can register an object they found
    return items.register(
        current_user,
        category_id=payload.category_id,
        location_id=payload.location_id,
        color_id=payload.color_id,
        collection_point_id=payload.collection_point_id,
        description=payload.description,
        found_date=payload.found_date,
    )


@router.post("/counter", status_code=201, response_model=ItemOut)
def register_item_at_counter(
    payload: ItemCreate, current_user: CurrentUserDep, items: ItemServiceDep
):
    # fluxo 4.1, alternativa: o atendente registra o que deixaram no balcão, já em triagem
    return items.register_at_counter(
        current_user,
        category_id=payload.category_id,
        location_id=payload.location_id,
        color_id=payload.color_id,
        collection_point_id=payload.collection_point_id,
        description=payload.description,
        found_date=payload.found_date,
    )


@router.post("/{item_id}/receive", response_model=ItemOut)
def receive_item(
    item_id: int, payload: ReceiveIn, current_user: CurrentUserDep, items: ItemServiceDep
):
    # an action route, not a PATCH on the status: receiving has rules of its own (RN02, RN41)
    return items.receive(
        current_user, item_id, payload.collection_point_id, description=payload.description
    )


@router.get("/registered", response_model=list[ItemOut])
def list_registered_items(current_user: CurrentUserDep, items: ItemServiceDep):
    # RN02: the staff's queue of items waiting to be handed in at a counter
    return items.list_registered(current_user)


@router.post("/{item_id}/questions", response_model=ItemOut)
def publish_item(
    item_id: int, payload: TriageIn, current_user: CurrentUserDep, items: ItemServiceDep
):
    # RN20: o atendente escreve as perguntas na triagem, e o item entra no mural
    return items.publish(current_user, item_id, [(q.question, q.answer) for q in payload.questions])


@router.get("/triage", response_model=list[ItemOut])
def list_items_in_triage(current_user: CurrentUserDep, items: ItemServiceDep):
    # a fila da triagem: itens já nos pontos de quem pediu, ainda sem perguntas
    return items.list_in_triage(current_user)


@router.get("/mine", response_model=list[ItemOut])
def list_my_items(current_user: CurrentUserDep, items: ItemServiceDep):
    # RN53: the finder follows the status of what they registered; ItemOut has no claimant
    return items.list_mine(current_user)


@router.post("/{item_id}/transfer", response_model=ItemTransferOut)
def transfer_item(
    item_id: int, payload: TransferIn, current_user: CurrentUserDep, items: ItemServiceDep
):
    # o atendente da origem envia, e o item fica em transferência até o destino confirmar
    return items.transfer(current_user, item_id, payload.transfer_to_id)


@router.post("/{item_id}/arrive", response_model=ItemTransferOut)
def arrive_item(item_id: int, current_user: CurrentUserDep, items: ItemServiceDep):
    # o atendente do destino confirma que o item chegou
    return items.arrive(current_user, item_id)


@router.get("/transfers", response_model=list[ItemTransferOut])
def list_items_in_transfer(current_user: CurrentUserDep, items: ItemServiceDep):
    # itens saindo ou chegando nos pontos de quem pediu
    return items.list_in_transfer(current_user)


@router.post("/{item_id}/cancel", response_model=ItemOut)
def cancel_item(item_id: int, current_user: CurrentUserDep, items: ItemServiceDep):
    # RN01: o achador desiste do registro antes de levar o item ao balcão
    return items.cancel(current_user, item_id)


@router.post("/{item_id}/dispose", response_model=ItemOut)
def dispose_item(item_id: int, current_user: CurrentUserDep, items: ItemServiceDep):
    # RN04: o atendente do ponto doou ou descartou o item expirado
    return items.dispose(current_user, item_id)


@router.get("/expired", response_model=list[ItemOut])
def list_expired_items(current_user: CurrentUserDep, items: ItemServiceDep):
    # a fila da destinação: itens expirados nos pontos de quem pediu
    return items.list_expired(current_user)


@router.get("/{item_id}/history", response_model=list[CustodyRecordOut])
def item_history(item_id: int, current_user: CurrentUserDep, items: ItemServiceDep):
    # RN53: only the staff sees it; the service decides who that is
    return items.history(current_user, item_id)
