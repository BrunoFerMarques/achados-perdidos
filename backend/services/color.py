from domain.errors import ColorNameExists, ColorNotFound
from models import Color
from repositories.unit_of_work import UnitOfWork
from services.catalog import CatalogService


class ColorService(CatalogService[Color]):
    not_found = ColorNotFound
    name_exists = ColorNameExists

    def __init__(self, uow: UnitOfWork):
        super().__init__(uow, uow.colors)
