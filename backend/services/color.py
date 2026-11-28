from domain.errors import ColorNotFound
from models import Color
from repositories.color import ColorRepository
from services.catalog import CatalogService


class ColorService(CatalogService[Color]):
    model = Color
    not_found = ColorNotFound

    def _repository(self) -> ColorRepository:
        return self._uow.colors
