import os
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlmodel import Session
from testcontainers.community.postgres import PostgresContainer

# Tests run against a throwaway Postgres in Docker, never the real database.
# The container starts here, before any app module is imported, because the app's
# settings and its database engine are created at import time. Real environment
# variables take priority over backend/.env, so whatever .env says, the app connects
# to this container.
TEST_DATABASE_NAME = "vvet_test"

postgres = PostgresContainer(
    "postgres:17",
    username="postgres",
    password="postgres",
    dbname=TEST_DATABASE_NAME,
)
postgres.start()

os.environ["POSTGRES_SERVER"] = postgres.get_container_host_ip()
os.environ["POSTGRES_PORT"] = str(postgres.get_exposed_port(5432))
os.environ["POSTGRES_USER"] = postgres.username
os.environ["POSTGRES_PASSWORD"] = postgres.password
os.environ["POSTGRES_DB"] = postgres.dbname

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.db import engine, init_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from tests.utils.user import authentication_token_from_email  # noqa: E402
from tests.utils.utils import get_superuser_token_headers  # noqa: E402

# A last check, in case the setup above is ever changed by mistake.
if engine.url.host not in ("localhost", "127.0.0.1") or engine.url.database != TEST_DATABASE_NAME:
    postgres.stop()
    pytest.exit(
        f"Refusing to run tests against {engine.url.host}/{engine.url.database}",
        returncode=1,
    )

BACKEND_FOLDER = Path(__file__).resolve().parent.parent


def _run_migrations() -> None:
    # Building the schema with Alembic also checks that the migrations apply cleanly.
    alembic_config = Config(str(BACKEND_FOLDER / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_FOLDER / "app" / "alembic"))
    command.upgrade(alembic_config, "head")


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session, None, None]:
    _run_migrations()
    with Session(engine) as session:
        init_db(session)
        yield session
    engine.dispose()
    # Stopping the container deletes it, and every row the tests wrote with it.
    postgres.stop()


@pytest.fixture(scope="module")
def client() -> Generator[TestClient, None, None]:
    with TestClient(fastapi_app) as c:
        yield c


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )
