from domain.errors import LocationNotFound
from models import Location
from repositories.location import LocationRepository
from services.catalog import CatalogService


class LocationService(CatalogService[Location]):
    model = Location
    not_found = LocationNotFound

    def _repository(self) -> LocationRepository:
        return self._uow.locations
