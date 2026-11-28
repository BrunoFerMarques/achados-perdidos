import os

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import make_url

import migrate

SCHEMA = "legacy_migration_test"

# o que o script de SQL antigo deixava no banco
LEGACY_SQL = r"""
CREATE TABLE schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO schema_migrations (version) VALUES ('001_create_users.sql');

CREATE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

CREATE TABLE users (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name           TEXT        NOT NULL,
    email          TEXT        NOT NULL,
    password_hash  TEXT        NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT users_name_check CHECK (btrim(name) <> ''),
    CONSTRAINT users_email_check CHECK (email ~ '^[^@\s]+@[^@\s]+$')
);
CREATE UNIQUE INDEX users_email_key ON users (lower(email));
CREATE TRIGGER users_set_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

INSERT INTO users (name, email, password_hash) VALUES ('Maria Silva', 'maria@example.com', 'hash');
"""


@pytest.fixture
def empty_database(monkeypatch):
    # um schema separado faz de banco novo, assim o schema de teste não é mexido
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
    url = make_url(os.environ["DATABASE_URL"]).update_query_dict(
        {"options": f"-csearch_path={SCHEMA}"}
    )
    schema_url = url.render_as_string(hide_password=False)
    monkeypatch.setenv("DATABASE_URL", schema_url)

    yield schema_url

    with psycopg.connect(schema_url, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA {SCHEMA} CASCADE")


@pytest.fixture
def legacy_database(empty_database):
    with psycopg.connect(empty_database, autocommit=True) as conn:
        conn.execute(LEGACY_SQL)
    return empty_database


def test_legacy_database_is_handed_over_to_alembic_keeping_its_data(legacy_database):
    migrate.main()

    head = ScriptDirectory.from_config(Config(migrate.ALEMBIC_INI)).get_current_head()
    with psycopg.connect(legacy_database) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [(head,)]
        assert conn.execute("SELECT to_regclass('schema_migrations')").fetchone() == (None,)
        assert conn.execute("SELECT email FROM users").fetchall() == [("maria@example.com",)]


def test_migrating_a_handed_over_database_again_changes_nothing(legacy_database):
    migrate.main()

    migrate.main()

    with psycopg.connect(legacy_database) as conn:
        assert conn.execute("SELECT count(*) FROM users").fetchone() == (1,)


# --- b7c3e9a14f20: a coluna active das listas fixas ---

CATALOG_TABLES = ("categories", "locations", "colors")
BEFORE_ACTIVE = "5d2e8c41b7a9"
ADD_ACTIVE = "b7c3e9a14f20"


def alembic() -> Config:
    return Config(migrate.ALEMBIC_INI)


def entries(conn) -> dict[str, list[str]]:
    return {
        table: [row[0] for row in conn.execute(f"SELECT name FROM {table} ORDER BY id")]
        for table in CATALOG_TABLES
    }


def test_adding_active_keeps_every_entry_and_turns_it_active(empty_database):
    command.upgrade(alembic(), BEFORE_ACTIVE)
    with psycopg.connect(empty_database, autocommit=True) as conn:
        # uma entrada criada antes da migração, além das que vêm das migrações
        conn.execute("INSERT INTO categories (name) VALUES ('Guarda-chuvas')")
        before = entries(conn)

    command.upgrade(alembic(), ADD_ACTIVE)

    with psycopg.connect(empty_database) as conn:
        assert entries(conn) == before
        assert {
            table: conn.execute(f"SELECT bool_and(active) FROM {table}").fetchone()[0]
            for table in CATALOG_TABLES
        } == dict.fromkeys(CATALOG_TABLES, True)


def test_active_is_a_required_boolean_that_defaults_to_true(empty_database):
    command.upgrade(alembic(), ADD_ACTIVE)

    with psycopg.connect(empty_database) as conn:
        columns = conn.execute(
            "SELECT table_name, data_type, is_nullable, column_default"
            " FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND column_name = 'active'"
            " ORDER BY table_name"
        ).fetchall()
    assert columns == [
        ("categories", "boolean", "NO", "true"),
        ("colors", "boolean", "NO", "true"),
        ("locations", "boolean", "NO", "true"),
    ]


def test_downgrade_drops_active_and_keeps_the_entries(empty_database):
    command.upgrade(alembic(), ADD_ACTIVE)
    with psycopg.connect(empty_database, autocommit=True) as conn:
        conn.execute("UPDATE colors SET active = false WHERE name = 'Bege'")
        before = entries(conn)

    command.downgrade(alembic(), BEFORE_ACTIVE)

    with psycopg.connect(empty_database) as conn:
        assert entries(conn) == before
        assert conn.execute(
            "SELECT count(*) FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND column_name = 'active'"
        ).fetchone() == (0,)


def test_upgrading_again_after_the_downgrade_brings_every_entry_back_active(empty_database):
    # o downgrade perde quem estava desativado: na volta, todas nascem ativas
    command.upgrade(alembic(), ADD_ACTIVE)
    with psycopg.connect(empty_database, autocommit=True) as conn:
        conn.execute("UPDATE colors SET active = false WHERE name = 'Bege'")
    command.downgrade(alembic(), BEFORE_ACTIVE)

    command.upgrade(alembic(), ADD_ACTIVE)

    with psycopg.connect(empty_database) as conn:
        assert conn.execute("SELECT active FROM colors WHERE name = 'Bege'").fetchone() == (True,)
