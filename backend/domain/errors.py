class DomainError(Exception):
    """Uma regra de negócio recusou a operação. A mensagem vai pro cliente da API."""

    message = "Operação não permitida"

    def __init__(self, message: str | None = None):
        super().__init__(message or self.message)


class NotFoundError(DomainError):
    """Registro não encontrado."""


class ConflictError(DomainError):
    """Conflito com um dado que já existe."""


class UnauthorizedError(DomainError):
    """O cliente não se identificou."""


class ForbiddenError(DomainError):
    """O cliente se identificou, mas não tem permissão."""


class InvalidRequestError(DomainError):
    """Pedido bem formado, mas que não bate com o registro (ex.: número errado de respostas)."""


class InvalidCredentials(UnauthorizedError):
    message = "E-mail ou senha inválidos"


class NotAuthenticated(UnauthorizedError):
    message = "Não autenticado"


class InvalidToken(UnauthorizedError):
    message = "Token inválido ou expirado"


class PermissionDenied(ForbiddenError):
    message = "Sem permissão para esta operação"


class UserNotFound(NotFoundError):
    message = "Usuário não encontrado"


class EmailAlreadyExists(ConflictError):
    message = "E-mail já cadastrado"


class InvalidTransition(ConflictError):
    message = "Mudança de estado não permitida"


class CollectionPointNotFound(NotFoundError):
    message = "Ponto de coleta não encontrado"


class AttendantLinkNotFound(NotFoundError):
    message = "Atendente não vinculado a este ponto"


class CollectionPointNameExists(ConflictError):
    message = "Já existe um ponto de coleta com este nome"


class AttendantAlreadyLinked(ConflictError):
    message = "Atendente já vinculado a este ponto"


class UserIsNotAttendant(ConflictError):
    message = "O usuário não é atendente"


class LostReportNotFound(NotFoundError):
    message = "Relato de perda não encontrado"


class InvalidPickupCode(InvalidRequestError):
    # 422 e não 404: a reivindicação existe, o código digitado é que está errado
    message = "Código de retirada inválido"


class PickupCodeAlreadyUsed(ConflictError):
    message = "Código de retirada já usado"


class PickupCodeExpired(ConflictError):
    message = "Código de retirada vencido"


class ItemNotAtThisPoint(ConflictError):
    message = "O item não está neste ponto de coleta"


class DocumentNotChecked(ConflictError):
    message = "Confira o documento com foto antes de concluir a retirada"


class ItemNotFound(NotFoundError):
    message = "Item não encontrado"


class ClaimNotFound(NotFoundError):
    message = "Reivindicação não encontrada"


class OwnItemClaim(ForbiddenError):
    message = "Você não pode reivindicar um item que registrou"


class ClaimingBlocked(ForbiddenError):
    message = "Você está temporariamente bloqueado de reivindicar itens"


class ItemNotClaimable(ConflictError):
    message = "Este item não aceita reivindicações"


class ItemAlreadyClaimed(ConflictError):
    message = "Você já reivindicou este item"


class TooManyActiveClaims(ConflictError):
    message = "Você atingiu o limite de reivindicações ativas"


class ItemNotAvailable(ConflictError):
    message = "O item não está disponível"


class WrongAnswerCount(InvalidRequestError):
    message = "Responda todas as perguntas do item"


class InvalidQuestions(InvalidRequestError):
    # RN20: de 2 a 5, e uma resposta só de pontuação ficaria vazia e aceitaria resposta em branco
    message = "Escreva de 2 a 5 perguntas, cada uma com uma resposta que tenha letras ou números"


class CategoryNotFound(NotFoundError):
    message = "Categoria não encontrada"


class LocationNotFound(NotFoundError):
    message = "Local não encontrado"


class ColorNotFound(NotFoundError):
    message = "Cor não encontrada"


class ItemAlreadyAtThisPoint(InvalidRequestError):
    message = "O item já está neste ponto de coleta"


class ItemNotInTransfer(ConflictError):
    message = "O item não está em transferência"


class NotificationNotFound(NotFoundError):
    message = "Notificação não encontrada"


class CategoryNameExists(ConflictError):
    message = "Já existe uma categoria com este nome"


class LocationNameExists(ConflictError):
    message = "Já existe um local com este nome"


class ColorNameExists(ConflictError):
    message = "Já existe uma cor com este nome"


class CategoryInactive(InvalidRequestError):
    message = "Esta categoria foi desativada; escolha outra"


class LocationInactive(InvalidRequestError):
    message = "Este local foi desativado; escolha outro"


class ColorInactive(InvalidRequestError):
    message = "Esta cor foi desativada; escolha outra"


class DocumentsLookalikeCategory(ConflictError):
    # RN52: só a categoria Documentos esconde a descrição no mural
    message = "Documentos ficam na categoria Documentos; escolha outro nome"


class ProtectedCategory(ConflictError):
    # RN52: o mural esconde a descrição dos documentos pelo nome desta categoria
    message = "A categoria Documentos não pode ser renomeada nem desativada"
