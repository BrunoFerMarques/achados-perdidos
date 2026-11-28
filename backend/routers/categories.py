from fastapi import APIRouter

from dependencies import CategoryServiceDep, CurrentUserDep
from schemas.catalog import CatalogEntryIn
from schemas.category import CategoryOut

router = APIRouter(prefix="/v1/categories", tags=["categories"])


@router.get("", response_model=list[CategoryOut])
def list_categories(categories: CategoryServiceDep):
    # público: os formulários e os filtros do mural precisam da lista
    return categories.list_all()


@router.post("", status_code=201, response_model=CategoryOut)
def create_category(
    payload: CatalogEntryIn, current_user: CurrentUserDep, categories: CategoryServiceDep
):
    # só o admin acrescenta; o nome é único na lista (409)
    return categories.create(current_user, payload.name)


@router.patch("/{entry_id}", response_model=CategoryOut)
def rename_category(
    entry_id: int,
    payload: CatalogEntryIn,
    current_user: CurrentUserDep,
    categories: CategoryServiceDep,
):
    # renomear não muda os itens e relatos que já apontam para a entrada, só o nome mostrado
    return categories.rename(current_user, entry_id, payload.name)
