from fastapi import APIRouter

from dependencies import CategoryServiceDep, CurrentUserDep
from schemas.catalog import CatalogEntryCreate, CatalogEntryOut, CatalogEntryUpdate

# a lista é pública (os formulários e a listagem usam); criar e mudar é só do admin (403 no
# service)
router = APIRouter(prefix="/v1/categories", tags=["categories"])


@router.get("", response_model=list[CatalogEntryOut])
def list_categories(categories: CategoryServiceDep):
    return categories.list_all()


@router.post("", status_code=201, response_model=CatalogEntryOut)
def create_category(
    payload: CatalogEntryCreate, current_user: CurrentUserDep, categories: CategoryServiceDep
):
    return categories.create(current_user, payload.name)


@router.patch("/{category_id}", response_model=CatalogEntryOut)
def update_category(
    category_id: int,
    payload: CatalogEntryUpdate,
    current_user: CurrentUserDep,
    categories: CategoryServiceDep,
):
    return categories.update(current_user, category_id, payload.name, payload.active)
