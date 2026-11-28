from models import Category
from repositories.base import CatalogRepository


class CategoryRepository(CatalogRepository[Category]):
    model = Category
