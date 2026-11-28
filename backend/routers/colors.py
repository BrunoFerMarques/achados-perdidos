from fastapi import APIRouter

from dependencies import ColorServiceDep, CurrentUserDep
from schemas.catalog import CatalogEntryIn
from schemas.color import ColorOut

router = APIRouter(prefix="/v1/colors", tags=["colors"])


@router.get("", response_model=list[ColorOut])
def list_colors(colors: ColorServiceDep):
    # público: os formulários e os filtros do mural precisam da lista
    return colors.list_all()


@router.post("", status_code=201, response_model=ColorOut)
def create_color(payload: CatalogEntryIn, current_user: CurrentUserDep, colors: ColorServiceDep):
    # só o admin acrescenta; o nome é único na lista (409)
    return colors.create(current_user, payload.name)


@router.patch("/{entry_id}", response_model=ColorOut)
def rename_color(
    entry_id: int, payload: CatalogEntryIn, current_user: CurrentUserDep, colors: ColorServiceDep
):
    # renomear não muda os itens e relatos que já apontam para a entrada, só o nome mostrado
    return colors.rename(current_user, entry_id, payload.name)
