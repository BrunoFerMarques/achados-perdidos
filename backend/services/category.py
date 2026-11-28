from domain.errors import CategoryNotFound, ProtectedCategory
from domain.items import changes_documents_category
from models import Category
from repositories.unit_of_work import UnitOfWork
from services.catalog import CatalogService


class CategoryService(CatalogService[Category]):
    not_found = CategoryNotFound

    def __init__(self, uow: UnitOfWork):
        super().__init__(uow, uow.categories)

    def _check_change(self, entry: Category, name: str | None, active: bool | None) -> None:
        if changes_documents_category(entry.name, name, active):
            raise ProtectedCategory()
