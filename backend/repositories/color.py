from models import Color
from repositories.base import CatalogRepository


class ColorRepository(CatalogRepository[Color]):
    model = Color
