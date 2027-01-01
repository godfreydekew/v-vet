"""Which agent the router picks for each message."""

from types import SimpleNamespace

import pytest

from app.assistant import router
from app.models.whatsapp import IncomingMessage, WhatsAppUser
from app.services.terms import CURRENT_TERMS_VERSION

PHONE = "263771234567"
OK_RESPONSE = SimpleNamespace(status_code=200, text="")


@pytest.fixture
def handled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(router, "handle_guest_message", lambda **kwargs: calls.append("guest"))
    monkeypatch.setattr(router, "handle_farmer_message", lambda **kwargs: calls.append("farmer"))
    monkeypatch.setattr(router, "mark_whatsapp_message_as_read", lambda message_id: OK_RESPONSE)
    monkeypatch.setattr(router, "save_message", lambda **kwargs: None)
    monkeypatch.setattr(router, "send_terms_prompt", lambda **kwargs: calls.append("terms"))
    monkeypatch.setattr(
        router,
        "prompt_for_terms_if_sickness_is_not_active",
        lambda **kwargs: calls.append("terms-after-sickness"),
    )
    monkeypatch.setattr(router, "accept_terms_and_confirm", lambda **kwargs: calls.append("accepted"))
    return calls


def _farmer(*, consent_version: str | None = CURRENT_TERMS_VERSION) -> WhatsAppUser:
    return WhatsAppUser(
        phone=PHONE,
        hashed_password="x",
        is_fully_onboarded=True,
        consent_version=consent_version,
    )


def _text(text: str) -> IncomingMessage:
    return IncomingMessage(message_id="wamid.1", phone=PHONE, message_type="text", text=text, button_id=None)


def test_guests_go_to_the_guest_agent(handled) -> None:
    assert router.route_message(session=None, user=None, message=_text("hi"))
    assert handled == ["guest"]


def test_farmer_text_goes_to_the_farmer_agent(handled) -> None:
    assert router.route_message(session=None, user=_farmer(), message=_text("hi"))
    assert handled == ["farmer"]


def test_farmer_taps_stay_in_the_pipeline(handled) -> None:
    tap = IncomingMessage(
        message_id="wamid.2", phone=PHONE, message_type="interactive", text=None, button_id="register_animal"
    )

    assert router.route_message(session=None, user=_farmer(), message=tap) is False
    assert handled == []


def test_outdated_terms_greeting_asks_the_farmer_to_agree(handled) -> None:
    assert router.route_message(
        session=None, user=_farmer(consent_version=None), message=_text("Hi?")
    )
    assert handled == ["terms"]


def test_outdated_terms_agree_text_records_acceptance(handled) -> None:
    assert router.route_message(
        session=None, user=_farmer(consent_version="2026-01-01"), message=_text("I agree")
    )
    assert handled == ["accepted"]


def test_outdated_terms_block_typed_chat_until_the_farmer_agrees(handled) -> None:
    assert router.route_message(
        session=None,
        user=_farmer(consent_version=None),
        message=_text("How do I register an animal?"),
    )
    assert handled == ["terms"]


def test_outdated_terms_let_an_emergency_sickness_message_through(handled) -> None:
    assert router.route_message(
        session=None,
        user=_farmer(consent_version=None),
        message=_text("My cow cannot stand"),
    )
    assert handled == ["farmer", "terms-after-sickness"]

