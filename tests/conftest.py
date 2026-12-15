from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.config import ROOT, Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    config = Settings(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        jwt_secret="test-only-secret-key-00000000000000000000",
        access_token_minutes=60,
        _env_file=None,
    )
    migration = Config(str(ROOT / "alembic.ini"))
    migration.attributes["database_url"] = config.database_url
    command.upgrade(migration, "head")
    return config


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def register(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/auth/register", json={"username": username, "password": "test-password-23"})
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def headers(client: TestClient) -> dict[str, str]:
    return register(client, "buyer")


@pytest.fixture
def session_id(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post("/chat/session", headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


@pytest.fixture
def other_headers(client: TestClient) -> dict[str, str]:
    return register(client, "other_buyer")
