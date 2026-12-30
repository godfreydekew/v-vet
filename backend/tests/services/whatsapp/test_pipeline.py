from unittest.mock import MagicMock

from app.services.terms import CURRENT_TERMS_VERSION
from app.services.whatsapp.pipeline import WhatsAppConversationService


def test_flow_submission_uses_nested_form_data(monkeypatch) -> None:
    service = WhatsAppConversationService()

    user = MagicMock()
    user.phone = "447477837773"
    user.is_fully_onboarded = True
    user.consent_version = CURRENT_TERMS_VERSION

    flow = MagicMock()
    flow.handle.return_value = "Animal saved"

    monkeypatch.setattr(service, "_mark_read", lambda message_id: None)
    monkeypatch.setattr(
        "app.services.whatsapp.pipeline.get_whatsapp_user_by_phone",
        lambda session, phone: user,
    )
    monkeypatch.setattr(
        "app.services.whatsapp.pipeline.save_whatsapp_message",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr("app.flows.FLOW_REGISTRY", {"register_animal": flow})

    send_calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        service,
        "_send_and_persist",
        lambda *, session, user, phone, reply: send_calls.append((phone, reply)),
    )

    message_obj = {
        "id": "wamid.test",
        "interactive": {
            "type": "nfm_reply",
            "nfm_reply": {
                "response_json": (
                    "{"
                    '"flow_token":"register_animal",'
                    '"screen":"REGISTER_ANIMAL",'
                    '"version":"3",'
                    '"data":{'
                    '"name":"Bessie",'
                    '"species":"cow",'
                    '"breed":"ankole"'
                    "}"
                    "}"
                )
            },
        },
    }

    session = MagicMock()

    service._handle_flow_submission(
        session=session, phone=user.phone, message_obj=message_obj
    )

    flow.handle.assert_called_once_with(
        data={"name": "Bessie", "species": "cow", "breed": "ankole"},
        user=user,
        session=session,
    )
    assert send_calls == [(user.phone, "Animal saved")]


def test_form_is_not_saved_until_current_terms_are_accepted(monkeypatch) -> None:
    service = WhatsAppConversationService()
    user = MagicMock()
    user.phone = "447477837773"
    user.is_fully_onboarded = True
    user.consent_version = None
    flow = MagicMock()
    prompts: list[bool] = []

    monkeypatch.setattr(service, "_mark_read", lambda message_id: None)
    monkeypatch.setattr(
        "app.services.whatsapp.pipeline.get_whatsapp_user_by_phone",
        lambda session, phone: user,
    )
    monkeypatch.setattr("app.flows.FLOW_REGISTRY", {"register_animal": flow})
    monkeypatch.setattr(
        "app.services.terms.send_terms_prompt",
        lambda *, session, user, form_not_saved=False: prompts.append(form_not_saved),
    )

    message_obj = {
        "id": "wamid.test",
        "interactive": {
            "type": "nfm_reply",
            "nfm_reply": {
                "response_json": '{"flow_token":"register_animal","data":{"name":"Bessie"}}'
            },
        },
    }

    service._handle_flow_submission(
        session=MagicMock(), phone=user.phone, message_obj=message_obj
    )

    flow.handle.assert_not_called()
    assert prompts == [True]
