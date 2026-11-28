from domain.errors import LocationNotFound
from models import Location
from repositories.unit_of_work import UnitOfWork
from services.catalog import CatalogService


class LocationService(CatalogService[Location]):
    not_found = LocationNotFound

    def __init__(self, uow: UnitOfWork):
        super().__init__(uow, uow.locations)
