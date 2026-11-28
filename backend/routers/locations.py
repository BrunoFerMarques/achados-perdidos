from fastapi import APIRouter

from dependencies import CurrentUserDep, LocationServiceDep
from schemas.catalog import CatalogEntryCreate, CatalogEntryOut, CatalogEntryUpdate

# a lista é pública (os formulários e a listagem usam); criar e mudar é só do admin (403 no
# service)
router = APIRouter(prefix="/v1/locations", tags=["locations"])


@router.get("", response_model=list[CatalogEntryOut])
def list_locations(locations: LocationServiceDep):
    return locations.list_all()


@router.post("", status_code=201, response_model=CatalogEntryOut)
def create_location(
    payload: CatalogEntryCreate, current_user: CurrentUserDep, locations: LocationServiceDep
):
    return locations.create(current_user, payload.name)


@router.patch("/{location_id}", response_model=CatalogEntryOut)
def update_location(
    location_id: int,
    payload: CatalogEntryUpdate,
    current_user: CurrentUserDep,
    locations: LocationServiceDep,
):
    return locations.update(current_user, location_id, payload.name, payload.active)
