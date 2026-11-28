from domain.errors import CategoryNotFound, ProtectedCategory
from domain.items import DOCUMENTS_CATEGORY
from models import Category
from repositories.category import CategoryRepository
from services.catalog import CatalogService


class CategoryService(CatalogService[Category]):
    model = Category
    not_found = CategoryNotFound

    def _repository(self) -> CategoryRepository:
        return self._uow.categories

    def _check_rename(self, entry: Category) -> None:
        # RN52: o mural mostra um texto fixo e a busca pula os documentos pelo nome da categoria;
        # renomeada, os documentos apareceriam com o nome do dono
        if entry.name == DOCUMENTS_CATEGORY:
            raise ProtectedCategory()
