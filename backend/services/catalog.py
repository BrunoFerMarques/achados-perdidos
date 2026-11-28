from collections.abc import Sequence

from domain.errors import NotFoundError
from domain.permissions import can_manage_catalog, ensure
from models import Category, Color, Location, User
from repositories.unit_of_work import UnitOfWork

type Entry = Category | Location | Color


class CatalogService[T: Entry]:
    """Uma das três listas fixas (categorias, locais e cores): qualquer um lista, e o admin
    acrescenta e renomeia. As três são iguais por dentro, então cada service só diz qual tabela
    e qual erro de "não encontrado" usar.

    Não há exclusão: os itens e os relatos apontam para as entradas, e apagar uma quebraria o
    histórico deles. Para tirar uma opção de uso, o admin renomeia."""

    model: type[T]
    not_found: type[NotFoundError]

    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    def _repository(self):
        # cada subclasse diz qual repository do Unit of Work é o dela
        raise NotImplementedError

    def list_all(self) -> Sequence[T]:
        return self._repository().list_all()

    def create(self, actor: User, name: str) -> T:
        ensure(can_manage_catalog(actor))
        entry = self.model(name=name)
        self._repository().add(entry)
        # nome repetido vira 409 no commit (CatalogNameExists, pelo nome da constraint única)
        self._uow.commit()
        return entry

    def rename(self, actor: User, entry_id: int, name: str) -> T:
        ensure(can_manage_catalog(actor))
        entry = self._repository().get(entry_id)
        if entry is None:
            raise self.not_found()
        self._check_rename(entry)
        entry.name = name
        self._uow.commit()
        return entry

    def _check_rename(self, entry: T) -> None:
        # a regra extra de uma lista (a categoria Documentos, RN52); nas outras, nada
        return None
