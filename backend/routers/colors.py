from fastapi import APIRouter

from dependencies import ColorServiceDep, CurrentUserDep
from schemas.catalog import CatalogEntryCreate, CatalogEntryOut, CatalogEntryUpdate

# a lista é pública (os formulários e a listagem usam); criar e mudar é só do admin (403 no
# service)
router = APIRouter(prefix="/v1/colors", tags=["colors"])


@router.get("", response_model=list[CatalogEntryOut])
def list_colors(colors: ColorServiceDep):
    return colors.list_all()


@router.post("", status_code=201, response_model=CatalogEntryOut)
def create_color(
    payload: CatalogEntryCreate, current_user: CurrentUserDep, colors: ColorServiceDep
):
    return colors.create(current_user, payload.name)


@router.patch("/{color_id}", response_model=CatalogEntryOut)
def update_color(
    color_id: int,
    payload: CatalogEntryUpdate,
    current_user: CurrentUserDep,
    colors: ColorServiceDep,
):
    return colors.update(current_user, color_id, payload.name, payload.active)
