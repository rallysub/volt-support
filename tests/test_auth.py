import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings


def test_registration_login_and_password_hash(client: TestClient, settings: Settings) -> None:
    credentials = {"username": "Demo_Buyer", "password": "my-test-password"}
    account = client.post("/auth/register", json=credentials)

    assert account.status_code == 201
    assert account.json()["user"]["username"] == "demo_buyer"
    assert client.post("/auth/register", json=credentials).status_code == 409
    assert client.post("/auth/login", json={**credentials, "password": "incorrect"}).status_code == 401
    auth = client.post("/auth/login", json=credentials)
    assert auth.status_code == 200
    assert client.post("/chat/session", headers={"Authorization": f"Bearer {auth.json()['access_token']}"}).status_code == 201
    assert client.get("/chat/sessions", headers={"Authorization": "Bearer invalid"}).status_code == 401

    db_path = Path(settings.database_url.removeprefix("sqlite+aiosqlite:///"))
    with sqlite3.connect(db_path) as conn:
        saved_hash = conn.execute("SELECT password_hash FROM users").fetchone()[0]
    assert saved_hash.startswith("$argon2id$")
    assert credentials["password"] not in saved_hash
