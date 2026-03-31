from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_healthcheck() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_session() -> None:
    response = client.post(
        "/api/v1/chat/session",
        json={
            "contact": {
                "name": "Joao",
                "phone": "+5511999999999",
                "email": "joao@email.com",
            },
            "channel": "webchat",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["conversation"]["state"] == "ATENDIMENTO"
    assert payload["messages"] == []


def test_send_message_requires_existing_conversation() -> None:
    response = client.post(
        "/api/v1/chat/messages",
        json={
            "conversation_id": "missing",
            "message": {
                "author": "CLIENT",
                "content": "Ola",
                "content_type": "text",
            },
        },
    )

    assert response.status_code == 404
