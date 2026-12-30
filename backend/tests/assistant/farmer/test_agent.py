"""The farmer agent's message handling, with the model, the context and WhatsApp replaced by fakes."""

from types import SimpleNamespace

import pytest

from app.assistant.farmer import agent
from app.models.whatsapp import IncomingMessage, WhatsAppUser

PHONE = "263771234567"


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    recorded = SimpleNamespace(
        saved=[],
        sent=[],
        menus=[],
        model_calls=[],
        reply="Hello Tendai!",
        error=None,
        active_state=None,
        menu_sent=True,
        menu_error=None,
    )

    def fake_generate_with_tools(*, system_prompt, messages, tools, run_tool):  # noqa: ARG001
        recorded.model_calls.append(
            {"system_prompt": system_prompt, "messages": messages}
        )
        if recorded.error is not None:
            raise recorded.error
        return recorded.reply

    def fake_send_main_menu(*, phone, body=None):
        recorded.menus.append((phone, body))
        if recorded.menu_error is not None:
            raise recorded.menu_error
        return recorded.menu_sent

    history = [
        SimpleNamespace(role="assistant", content="Welcome!"),
        SimpleNamespace(role="farmer", content="hi"),
    ]
    monkeypatch.setattr(agent, "generate_with_tools", fake_generate_with_tools)
    monkeypatch.setattr(
        agent, "build_farmer_context", lambda **kwargs: "# Herd\nBessie"
    )
    monkeypatch.setattr(agent, "get_conversation_history", lambda **kwargs: history)
    monkeypatch.setattr(
        agent, "get_active_state", lambda **kwargs: recorded.active_state
    )
    monkeypatch.setattr(agent, "send_main_menu", fake_send_main_menu)
    monkeypatch.setattr(
        agent,
        "save_message",
        lambda *, session, user, role, content: recorded.saved.append((role, content)),  # noqa: ARG005
    )
    monkeypatch.setattr(
        agent,
        "send_text",
        lambda *, session, user, text: recorded.sent.append(text),  # noqa: ARG005
    )
    return recorded


def _handle(
    text: str,
    *,
    full_name: str | None = None,
    preferred_language: str | None = None,
    session: object | None = None,
) -> None:
    user = WhatsAppUser(
        phone=PHONE,
        hashed_password="x",
        is_fully_onboarded=True,
        full_name=full_name,
        preferred_language=preferred_language,
    )
    message = IncomingMessage(
        message_id="wamid.1",
        phone=PHONE,
        message_type="text",
        text=text,
        button_id=None,
    )
    agent.handle_farmer_message(session=session, user=user, message=message)


def test_message_is_saved_answered_and_sent(fakes) -> None:
    _handle("How is Bessie?")

    assert fakes.saved == [("farmer", "How is Bessie?")]
    assert fakes.sent == ["Hello Tendai!"]
    call = fakes.model_calls[0]
    assert call["system_prompt"].startswith(agent.FARMER_INSTRUCTIONS)
    assert call["system_prompt"].endswith("# Herd\nBessie")
    assert call["messages"] == [
        {"role": "assistant", "content": "Welcome!"},
        {"role": "user", "content": "hi"},
    ]


def test_empty_reply_sends_nothing(fakes) -> None:
    fakes.reply = ""

    _handle("I want to register my cow")

    assert fakes.sent == []


def test_model_failure_sends_an_apology(fakes) -> None:
    fakes.error = RuntimeError("OpenAI is down")

    _handle("How is Bessie?")

    assert fakes.sent == [agent.FAILED_MESSAGE]


def test_hello_sends_a_short_greeting_and_the_menu(fakes) -> None:
    _handle("hi", full_name="Tendai Moyo", preferred_language="english")

    assert fakes.model_calls == []
    assert fakes.sent == []
    assert fakes.menus == [(PHONE, "Hi Tendai. Tap *View Menu* below.")]
    assert fakes.saved == [
        ("farmer", "hi"),
        ("assistant", "[Menu sent] Hi Tendai. Tap *View Menu* below."),
    ]


def test_shona_hello_uses_the_farmers_language(fakes) -> None:
    _handle("mhoro", full_name="Tendai Moyo", preferred_language="shona")

    assert fakes.menus == [(PHONE, "Mhoro Tendai. Dzvanya *View Menu* pazasi.")]
    assert fakes.model_calls == []


def test_hello_during_a_task_still_goes_to_the_model(
    fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeFlow:
        def note_follow_up_text(self, **kwargs):  # noqa: ARG002
            return None

    fakes.active_state = SimpleNamespace(
        flow="report_sickness", step="describe_symptoms"
    )
    monkeypatch.setattr("app.flows.report_sickness_context.TriageContextFlow", FakeFlow)

    _handle("hi", session=object())

    assert fakes.menus == []
    assert fakes.sent == ["Hello Tendai!"]
    assert len(fakes.model_calls) == 1


def test_failed_menu_send_still_replies(fakes) -> None:
    fakes.menu_sent = False

    _handle("hi", full_name="Tendai Moyo", preferred_language="english")

    assert fakes.menus == [(PHONE, "Hi Tendai. Tap *View Menu* below.")]
    assert fakes.sent == ["Hello Tendai!"]
    assert len(fakes.model_calls) == 1


def test_menu_send_exception_still_replies(fakes) -> None:
    fakes.menu_error = RuntimeError("WhatsApp is down")

    _handle("hi", full_name="Tendai Moyo", preferred_language="english")

    assert fakes.sent == ["Hello Tendai!"]
    assert len(fakes.model_calls) == 1


def test_emergency_follow_up_skips_the_model(
    fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeFlow:
        def note_follow_up_text(self, **kwargs):  # noqa: ARG002
            return "🚨 CRITICAL ALERT: contact a vet now."

    monkeypatch.setattr("app.flows.report_sickness_context.TriageContextFlow", FakeFlow)
    user = WhatsAppUser(phone=PHONE, hashed_password="x", is_fully_onboarded=True)
    message = IncomingMessage(
        message_id="wamid.1",
        phone=PHONE,
        message_type="text",
        text="cannot stand",
        button_id=None,
    )

    agent.handle_farmer_message(session=object(), user=user, message=message)

    assert fakes.sent == ["🚨 CRITICAL ALERT: contact a vet now."]
    assert fakes.model_calls == []


def test_prompt_contains_the_fact_sheet() -> None:
    assert "{fact_sheet}" not in agent.FARMER_INSTRUCTIONS
    assert "## Cost" in agent.FARMER_INSTRUCTIONS
    assert "Include the menu on that greeting." in agent.FARMER_INSTRUCTIONS
    assert "If a task is in progress and they greet you" in agent.FARMER_INSTRUCTIONS
    assert "Always include the menu on a greeting." not in agent.FARMER_INSTRUCTIONS
    assert "Do this even if the description sounds urgent." in agent.FARMER_INSTRUCTIONS
    assert "Do not only warn them in chat." in agent.FARMER_INSTRUCTIONS
