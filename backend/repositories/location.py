from models import Location
from repositories.base import CatalogRepository


class LocationRepository(CatalogRepository[Location]):
    model = Location
