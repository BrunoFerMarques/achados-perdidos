"""add triage to items

Revision ID: 5d2e8c41b7a9
Revises: 622d5ffa29d2
Create Date: 2026-11-27 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5d2e8c41b7a9"
down_revision: str | Sequence[str] | None = "622d5ffa29d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# antes e depois da triagem: o status novo do item e o tipo novo do histórico
OLD_STATUSES = (
    "'registrado', 'disponivel', 'em_transferencia', 'reservado', "
    "'devolvido', 'expirado', 'destinado', 'cancelado'"
)
NEW_STATUSES = (
    "'registrado', 'em_triagem', 'disponivel', 'em_transferencia', "
    "'reservado', 'devolvido', 'expirado', 'destinado', 'cancelado'"
)
OLD_EVENTS = (
    "'registro', 'recebimento', 'transferencia_saida', "
    "'transferencia_chegada', 'reserva', 'liberacao', 'devolucao', 'expiracao', "
    "'destinacao', 'cancelamento'"
)
NEW_EVENTS = (
    "'registro', 'recebimento', 'publicacao', 'transferencia_saida', "
    "'transferencia_chegada', 'reserva', 'liberacao', 'devolucao', 'expiracao', "
    "'destinacao', 'cancelamento'"
)


def replace_check(table: str, column: str, values: str) -> None:
    name = op.f(f"{table}_{column}_check")
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"{column} IN ({values})")


def upgrade() -> None:
    # o item recebido fica em triagem até o atendente cadastrar as perguntas (publicacao)
    replace_check("items", "status", NEW_STATUSES)
    replace_check("custody_records", "event", NEW_EVENTS)


def downgrade() -> None:
    # falha se ainda houver item em triagem ou linha de publicacao: o histórico não é apagado (RN43)
    replace_check("custody_records", "event", OLD_EVENTS)
    replace_check("items", "status", OLD_STATUSES)
