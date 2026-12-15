from uuid import UUID, uuid4

from fastapi.testclient import TestClient


def test_create_session(client: TestClient, headers: dict[str, str]) -> None:
    assert client.post("/chat/session").status_code == 401
    response = client.post("/chat/session", headers=headers)

    assert response.status_code == 201
    session = response.json()
    assert UUID(session["id"]).version == 4
    assert session["created_at"].endswith("Z")
    assert client.get("/chat/sessions", headers=headers).json() == [session]
    assert client.get(f"/chat/history/{session['id']}", headers=headers).json() == []


def test_send_and_save_both_messages(client: TestClient, headers: dict[str, str], session_id: str) -> None:
    response = client.post(
        "/chat/message", headers=headers, json={"session_id": session_id, "text": "  Где мой заказ?  "}
    )

    assert response.status_code == 200
    exchange = response.json()
    assert exchange["user_message"]["text"] == "Где мой заказ?"
    assert exchange["user_message"]["sender"] == "user"
    assert exchange["bot_message"]["sender"] == "bot"
    assert "трек-номер" in exchange["bot_message"]["text"]
    history = client.get(f"/chat/history/{session_id}", headers=headers)
    assert history.json() == [exchange["user_message"], exchange["bot_message"]]
    assert client.get("/chat/sessions", headers=headers).json()[0]["title"] == "Где мой заказ?"


def test_history_is_private_and_can_be_cleared(
    client: TestClient, headers: dict[str, str], other_headers: dict[str, str], session_id: str
) -> None:
    history_url = f"/chat/history/{session_id}"
    for text in ("Оплата", "Несвязанный вопрос"):
        response = client.post("/chat/message", headers=headers, json={"session_id": session_id, "text": text})
        assert response.status_code == 200
    assert "Уточните" in response.json()["bot_message"]["text"]
    assert client.get(history_url).status_code == 401
    assert client.get(history_url, headers=other_headers).status_code == 404
    assert client.delete(history_url, headers=other_headers).status_code == 404
    assert client.get("/chat/sessions", headers=other_headers).json() == []
    assert client.post(
        "/chat/message", headers=other_headers, json={"session_id": session_id, "text": "Привет"}
    ).status_code == 404

    history = client.get(history_url, headers=headers)
    assert history.status_code == 200
    assert [message["sender"] for message in history.json()] == ["user", "bot", "user", "bot"]
    assert client.delete(history_url, headers=headers).status_code == 204
    assert client.get(history_url, headers=headers).json() == []


def test_validation_and_unknown_session(client: TestClient, headers: dict[str, str], session_id: str) -> None:
    for payload in (
        {"session_id": session_id, "text": "  "},
        {"session_id": session_id, "text": "а" * 1001},
        {"session_id": "invalid", "text": "Доставка"},
        {"session_id": session_id},
    ):
        assert client.post("/chat/message", headers=headers, json=payload).status_code == 422
    assert client.get("/chat/history/invalid", headers=headers).status_code == 422
    assert client.get(f"/chat/history/{uuid4()}", headers=headers).status_code == 404
    assert client.get(f"/chat/history/{session_id}", headers=headers).json() == []
