from fastapi import APIRouter

from dependencies import CurrentUserDep, LocationServiceDep
from schemas.catalog import CatalogEntryIn
from schemas.location import LocationOut

router = APIRouter(prefix="/v1/locations", tags=["locations"])


@router.get("", response_model=list[LocationOut])
def list_locations(locations: LocationServiceDep):
    # público: os formulários e os filtros do mural precisam da lista
    return locations.list_all()


@router.post("", status_code=201, response_model=LocationOut)
def create_location(
    payload: CatalogEntryIn, current_user: CurrentUserDep, locations: LocationServiceDep
):
    # só o admin acrescenta; o nome é único na lista (409)
    return locations.create(current_user, payload.name)


@router.patch("/{entry_id}", response_model=LocationOut)
def rename_location(
    entry_id: int,
    payload: CatalogEntryIn,
    current_user: CurrentUserDep,
    locations: LocationServiceDep,
):
    # renomear não muda os itens e relatos que já apontam para a entrada, só o nome mostrado
    return locations.rename(current_user, entry_id, payload.name)
