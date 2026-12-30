"""A guest can ask to delete their data before finishing sign-up."""

from types import SimpleNamespace

import pytest

from app.assistant.guest import agent as guest
from app.models.whatsapp import IncomingMessage, WhatsAppUser
from app.services import deletion_requests

PHONE = "263771234567"


@pytest.fixture
def handled(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    recorded = SimpleNamespace(started=[], confirmed=[], model_calls=[])

    monkeypatch.setattr(guest, "save_message", lambda **kwargs: None)
    monkeypatch.setattr(guest, "get_conversation_history", lambda **kwargs: [])
    monkeypatch.setattr(
        guest,
        "answer_guest",
        lambda **kwargs: recorded.model_calls.append(kwargs),
    )
    monkeypatch.setattr(
        deletion_requests,
        "start_deletion_request",
        lambda **kwargs: recorded.started.append("ask"),
    )
    monkeypatch.setattr(
        deletion_requests,
        "confirm_deletion_request",
        lambda **kwargs: recorded.confirmed.append("yes"),
    )
    return recorded


def _guest() -> WhatsAppUser:
    return WhatsAppUser(phone=PHONE, hashed_password="x", is_fully_onboarded=False)


def test_guest_delete_phrase_starts_the_request(handled) -> None:
    guest.handle_guest_message(
        session=None,
        user=_guest(),
        message=IncomingMessage(
            message_id="wamid.1",
            phone=PHONE,
            message_type="text",
            text="delete my data",
            button_id=None,
        ),
    )

    assert handled.started == ["ask"]
    assert handled.model_calls == []


def test_guest_confirm_tap_saves_the_request(handled) -> None:
    guest.handle_guest_message(
        session=None,
        user=_guest(),
        message=IncomingMessage(
            message_id="wamid.2",
            phone=PHONE,
            message_type="interactive",
            text=None,
            button_id=deletion_requests.DELETE_CONFIRM_ID,
        ),
    )

    assert handled.confirmed == ["yes"]
    assert handled.model_calls == []
