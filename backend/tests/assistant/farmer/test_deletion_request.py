"""A registered farmer can ask to delete their data without calling the model."""

from types import SimpleNamespace

import pytest

from app.assistant.farmer import agent
from app.models.whatsapp import IncomingMessage, WhatsAppUser
from app.services import deletion_requests

PHONE = "263771234567"


@pytest.fixture
def handled(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    recorded = SimpleNamespace(started=[], model_calls=[])

    monkeypatch.setattr(agent, "save_message", lambda **kwargs: None)
    monkeypatch.setattr(
        agent,
        "generate_with_tools",
        lambda **kwargs: recorded.model_calls.append(kwargs) or "Hello",
    )
    monkeypatch.setattr(agent, "build_farmer_context", lambda **kwargs: "")
    monkeypatch.setattr(agent, "get_conversation_history", lambda **kwargs: [])
    monkeypatch.setattr(agent, "get_active_state", lambda **kwargs: None)
    monkeypatch.setattr(
        deletion_requests,
        "start_deletion_request",
        lambda **kwargs: recorded.started.append("ask"),
    )
    return recorded


def test_delete_my_data_starts_the_request_and_skips_the_model(handled) -> None:
    user = WhatsAppUser(phone=PHONE, hashed_password="x", is_fully_onboarded=True)
    message = IncomingMessage(
        message_id="wamid.1",
        phone=PHONE,
        message_type="text",
        text="delete my data",
        button_id=None,
    )

    agent.handle_farmer_message(session=None, user=user, message=message)

    assert handled.started == ["ask"]
    assert handled.model_calls == []
