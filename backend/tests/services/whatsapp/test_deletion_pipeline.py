"""A menu tap for Delete My Data is handled before the other farmer flows."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.terms import CURRENT_TERMS_VERSION
from app.services.whatsapp.pipeline import WhatsAppConversationService


def test_delete_menu_tap_starts_the_request(monkeypatch) -> None:
    service = WhatsAppConversationService()
    user = MagicMock()
    user.phone = "263771234567"
    user.is_fully_onboarded = True
    user.consent_version = CURRENT_TERMS_VERSION
    started: list[str] = []

    monkeypatch.setattr(service, "_mark_read", lambda message_id: None)
    monkeypatch.setattr(
        "app.services.whatsapp.pipeline.get_whatsapp_user_by_phone",
        lambda session, phone: user,
    )
    monkeypatch.setattr(
        "app.services.whatsapp.pipeline.save_whatsapp_message",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.assistant.router.route_message",
        lambda **kwargs: False,
    )
    monkeypatch.setattr(
        "app.assistant.router.mark_whatsapp_message_as_read",
        lambda message_id: SimpleNamespace(status_code=200, text=""),
    )
    monkeypatch.setattr(
        "app.services.deletion_requests.start_deletion_request",
        lambda **kwargs: started.append("ask"),
    )

    service.process_message(
        session=MagicMock(),
        phone=user.phone,
        message_obj={
            "id": "wamid.test",
            "type": "interactive",
            "interactive": {
                "type": "list_reply",
                "list_reply": {"id": "delete_request", "title": "Delete My Data"},
            },
        },
    )

    assert started == ["ask"]
