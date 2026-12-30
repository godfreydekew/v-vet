"""The onboarding flow reads its form through OnboardingForm. No database, OpenAI or WhatsApp."""

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.flows import onboarding
from app.flows.onboarding import (
    CONSENT_REQUIRED_MESSAGE,
    CONSENT_VERSION,
    FORM_INVALID_MESSAGE,
    START_BODY,
    OnboardingFlow,
)
from app.models.whatsapp import WhatsAppUser

BACKEND = Path(__file__).resolve().parents[2]
ONBOARDING_FORM = BACKEND / "app" / "data" / "flows" / "onboarding.json"
GUEST_PROMPT = BACKEND / "app" / "assistant" / "guest" / "prompt.md"
VALID_FORM = {
    "full_name": " Tendai Moyo ",
    "district": "Gweru Rural",
    "preferred_language": "shona",
    "main_goal": "Health tracking",
    "animal_count": "12",
    "consent": True,
}


@pytest.fixture
def completed(monkeypatch: pytest.MonkeyPatch) -> list[WhatsAppUser]:
    finished: list[WhatsAppUser] = []

    def fake_complete_onboarding(*, session, user):  # noqa: ARG001
        finished.append(user)
        user.is_fully_onboarded = True
        return user

    monkeypatch.setattr("app.crud.complete_onboarding", fake_complete_onboarding)
    monkeypatch.setattr(onboarding, "send_main_menu", lambda **kwargs: True)
    return finished


def _guest() -> WhatsAppUser:
    return WhatsAppUser(phone="263771234567", hashed_password="x", animal_count=5)


def test_valid_form_saves_details_and_completes_onboarding(completed) -> None:
    user = _guest()
    session = MagicMock()

    reply = OnboardingFlow().handle(data=VALID_FORM, user=user, session=session)

    assert reply == ""
    assert completed == [user]
    assert (user.full_name, user.district, user.preferred_language) == (
        "Tendai Moyo",
        "Gweru Rural",
        "shona",
    )
    assert user.main_goal == "Health tracking"
    assert user.animal_count == 12
    assert user.consent_version == CONSENT_VERSION
    assert isinstance(user.consented_at, datetime)
    session.commit.assert_called_once()


def test_empty_animal_count_keeps_the_existing_value(completed) -> None:  # noqa: ARG001
    user = _guest()

    OnboardingFlow().handle(
        data={
            "full_name": "Tendai",
            "district": "Lupane",
            "preferred_language": "english",
            "main_goal": "Record keeping",
            "animal_count": "",
            "consent": "true",
        },
        user=user,
        session=MagicMock(),
    )

    assert user.animal_count == 5
    assert user.consent_version == CONSENT_VERSION


def test_invalid_form_is_not_saved(completed) -> None:
    user = _guest()
    session = MagicMock()

    reply = OnboardingFlow().handle(
        data={
            "full_name": "",
            "district": "Lupane",
            "preferred_language": "english",
            "main_goal": "x",
            "consent": True,
        },
        user=user,
        session=session,
    )

    assert reply == FORM_INVALID_MESSAGE
    assert completed == []
    assert user.full_name is None
    assert user.consented_at is None
    session.commit.assert_not_called()


@pytest.mark.parametrize("consent", [None, False, "false", ""])
def test_form_without_agreement_is_not_saved(completed, consent) -> None:
    user = _guest()
    session = MagicMock()
    data = {**VALID_FORM, "consent": consent}

    reply = OnboardingFlow().handle(data=data, user=user, session=session)

    assert reply == CONSENT_REQUIRED_MESSAGE
    assert completed == []
    assert user.full_name is None
    assert user.consented_at is None
    session.commit.assert_not_called()


def test_start_explains_what_will_be_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: dict = {}

    def fake_send_flow_message(**kwargs):
        sent.update(kwargs)
        return MagicMock(status_code=200)

    monkeypatch.setattr("app.core.config.settings.FLOW_ID_ONBOARDING", "flow-1")
    monkeypatch.setattr(onboarding, "send_flow_message", fake_send_flow_message)

    started = OnboardingFlow().start(
        phone="263771234567", user=_guest(), session=MagicMock()
    )

    assert started is True
    assert sent["body"] == START_BODY
    assert "delete this information at any time" in sent["body"]
    assert "agree before we save anything" in sent["body"]


def test_onboarding_form_requires_consent_and_links_the_privacy_notice() -> None:
    form = json.loads(ONBOARDING_FORM.read_text(encoding="utf-8"))
    children = form["screens"][0]["layout"]["children"]
    notice = children[0]
    fields = children[1]["children"]
    consent = next(field for field in fields if field.get("name") == "consent")
    footer = next(field for field in fields if field["type"] == "Footer")

    assert notice["type"] == "TextBody"
    assert "delete this information at any time" in notice["text"]
    assert consent["type"] == "OptIn"
    assert consent["required"] is True
    assert len(consent["label"]) <= 120
    assert consent["on-click-action"] == {
        "name": "open_url",
        "url": "https://vvet.org/privacy",
    }
    assert footer["on-click-action"]["payload"]["consent"] == "${form.consent}"


def test_guest_prompt_says_the_form_asks_for_agreement() -> None:
    prompt = GUEST_PROMPT.read_text(encoding="utf-8")

    assert "agree that V-Vet may store your details and your animals' records" in prompt
    assert "You can ask us to delete them later." in prompt
