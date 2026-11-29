from models import Color
from repositories.base import NamedRepository


class ColorRepository(NamedRepository[Color]):
    model = Color
