from models import Category
from repositories.base import NamedRepository


class CategoryRepository(NamedRepository[Category]):
    model = Category
