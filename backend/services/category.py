from domain.errors import (
    CategoryNameExists,
    CategoryNotFound,
    DocumentsLookalikeCategory,
    ProtectedCategory,
)
from domain.items import (
    DOCUMENTS_CATEGORY,
    changes_documents_category,
    looks_like_documents,
)
from models import Category
from repositories.unit_of_work import UnitOfWork
from services.catalog import CatalogService


class CategoryService(CatalogService[Category]):
    """A trava da RN52: a categoria Documentos fica como está, e nenhuma outra ganha nome de
    documento."""

    not_found = CategoryNotFound
    name_exists = CategoryNameExists

    def __init__(self, uow: UnitOfWork):
        super().__init__(uow, uow.categories)

    def _check_change(self, entry: Category | None, name: str | None, active: bool | None) -> None:
        if entry is not None and entry.name == DOCUMENTS_CATEGORY:
            # a própria Documentos só aceita o que a mantém como está
            if changes_documents_category(entry.name, name, active):
                raise ProtectedCategory()
            return
        super()._check_change(entry, name, active)
        if name is not None and looks_like_documents(name):
            raise DocumentsLookalikeCategory()
