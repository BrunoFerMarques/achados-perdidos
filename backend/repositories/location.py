from models import Location
from repositories.base import NamedRepository


class LocationRepository(NamedRepository[Location]):
    model = Location
