"""Versioned farmer terms of service."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.models.whatsapp import WhatsAppUser
from app.services import terms

PHONE = "263771234567"
TERMS_PAGE = (
    Path(__file__).resolve().parents[3]
    / "frontend"
    / "src"
    / "pages"
    / "public"
    / "Terms.tsx"
)


def _farmer(*, consent_version: str | None) -> WhatsAppUser:
    return WhatsAppUser(
        phone=PHONE,
        hashed_password="x",
        is_fully_onboarded=True,
        consent_version=consent_version,
    )


def test_current_terms_version_matches_the_public_terms_page() -> None:
    page = TERMS_PAGE.read_text(encoding="utf-8")

    assert f'export const TERMS_VERSION = "{terms.CURRENT_TERMS_VERSION}"' in page


def test_farmer_without_the_current_version_needs_to_agree() -> None:
    assert terms.farmer_needs_current_terms(_farmer(consent_version=None))
    assert terms.farmer_needs_current_terms(_farmer(consent_version="2026-01-01"))
    assert not terms.farmer_needs_current_terms(
        _farmer(consent_version=terms.CURRENT_TERMS_VERSION)
    )


def test_sickness_messages_can_continue_before_terms_are_accepted() -> None:
    farmer = _farmer(consent_version=None)

    assert terms.message_looks_like_sickness("My cow cannot stand")
    assert terms.message_looks_like_sickness("She is not eating")
    assert not terms.message_looks_like_sickness("How do I register an animal?")
    assert terms.chat_can_continue_before_terms(
        session=None, user=farmer, text="My cow cannot stand"
    )


def test_sickness_taps_can_continue_before_terms_are_accepted() -> None:
    assert terms.sickness_tap_can_continue("report_sickness")
    assert terms.sickness_tap_can_continue("select_animal_1")
    assert terms.sickness_tap_can_continue("ctx_worse")
    assert not terms.sickness_tap_can_continue("register_animal")


def test_accepting_terms_saves_the_current_version_and_sends_the_menu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = _farmer(consent_version=None)
    session = MagicMock()
    menus: list[tuple[str, str]] = []
    texts: list[str] = []
    saved: list[str] = []

    def fake_send_main_menu(*, phone: str, body: str) -> bool:
        menus.append((phone, body))
        return True

    monkeypatch.setattr(terms, "send_main_menu", fake_send_main_menu)
    monkeypatch.setattr(
        terms,
        "send_text",
        lambda *, session, user, text: texts.append(text),  # noqa: ARG005
    )
    monkeypatch.setattr(
        terms,
        "save_message",
        lambda *, session, user, role, content: saved.append(content),  # noqa: ARG005
    )

    terms.accept_terms_and_confirm(session=session, user=user)

    assert user.consent_version == terms.CURRENT_TERMS_VERSION
    assert user.consented_at is not None
    assert menus == [(PHONE, terms.TERMS_ACCEPTED_MESSAGE)]
    assert "View Menu" in terms.TERMS_ACCEPTED_MESSAGE
    assert texts == []
    assert saved == [f"[Menu sent] {terms.TERMS_ACCEPTED_MESSAGE}"]
    session.commit.assert_called()


def test_accepting_terms_falls_back_to_text_if_the_menu_cannot_be_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = _farmer(consent_version=None)
    session = MagicMock()
    texts: list[str] = []
    monkeypatch.setattr(terms, "send_main_menu", lambda **kwargs: False)
    monkeypatch.setattr(
        terms,
        "send_text",
        lambda *, session, user, text: texts.append(text),  # noqa: ARG005
    )

    terms.accept_terms_and_confirm(session=session, user=user)

    assert texts == [terms.TERMS_ACCEPTED_MESSAGE]


def test_greeting_with_extra_punctuation_is_still_a_greeting() -> None:
    assert terms.farmer_greeted("Hi?")
    assert terms.farmer_agreed_in_text("I agree!")


def test_form_not_saved_prompt_says_the_form_was_not_saved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: dict = {}

    def fake_send_buttons(*, session, user, text, buttons):  # noqa: ARG001
        sent["text"] = text
        sent["buttons"] = buttons

    monkeypatch.setattr(terms, "send_buttons", fake_send_buttons)
    terms.send_terms_prompt(
        session=MagicMock(),
        user=_farmer(consent_version=None),
        form_not_saved=True,
    )

    assert "That form was not saved." in sent["text"]
    assert sent["buttons"] == [terms.TERMS_AGREE_BUTTON]


def test_terms_prompt_links_the_current_terms(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: dict = {}

    def fake_send_buttons(*, session, user, text, buttons):  # noqa: ARG001
        sent["text"] = text
        sent["buttons"] = buttons

    monkeypatch.setattr(terms, "send_buttons", fake_send_buttons)
    terms.send_terms_prompt(session=MagicMock(), user=_farmer(consent_version=None))

    assert terms.TERMS_URL in sent["text"]
    assert sent["buttons"] == [terms.TERMS_AGREE_BUTTON]
