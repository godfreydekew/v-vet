import logging
import string
from datetime import datetime, timezone

from sqlmodel import Session

from app.assistant.messaging import save_message, send_buttons, send_text
from app.models.whatsapp import WhatsAppUser
from app.services.whatsapp.menu import send_main_menu

logger = logging.getLogger(__name__)

# Bump this when the terms of service change. Farmers who accepted an older
# version are asked to agree again.
CURRENT_TERMS_VERSION = "2026-12-30"
TERMS_URL = "https://vvet.org/terms"
TERMS_AGREE_BUTTON_ID = "terms_agree"
TERMS_AGREE_BUTTON = {"id": TERMS_AGREE_BUTTON_ID, "title": "I agree"}

TERMS_PROMPT = (
    f"Please read V-Vet's terms of service: {TERMS_URL}\n\n"
    "They explain that we store your details and your animals' records, "
    "and that you can ask us to delete this information at any time. "
    "Tap *I agree* to keep using V-Vet."
)
TERMS_ACCEPTED_MESSAGE = "Thank you. You can keep using V-Vet. Tap *View Menu* below."
FORM_NOT_SAVED_PROMPT = (
    "That form was not saved. Please agree to the terms of service first, "
    "then send the form again.\n\n" + TERMS_PROMPT
)

_AGREE_WORDS = {"i agree", "agree", "i accept", "accept"}
_GREETINGS = {
    "hi",
    "hello",
    "hey",
    "good morning",
    "good afternoon",
    "good evening",
    "mhoro",
    "makadii",
    "mangwanani",
    "masikati",
    "manheru",
    "sawubona",
    "salibonani",
    "livukile",
}
_SICKNESS_TAP_PREFIXES = (
    "select_animal_",
    "sickness_more_",
    "ctx_",
    "followup_",
)


def farmer_has_current_terms(user: WhatsAppUser) -> bool:
    return user.consent_version == CURRENT_TERMS_VERSION


def farmer_needs_current_terms(user: WhatsAppUser | None) -> bool:
    return (
        user is not None
        and user.is_fully_onboarded
        and not farmer_has_current_terms(user)
    )


def _normalised_text(text: str | None) -> str:
    if text is None:
        return ""
    return text.lower().strip(string.punctuation + string.whitespace)


def farmer_agreed_in_text(text: str | None) -> bool:
    return _normalised_text(text) in _AGREE_WORDS


def farmer_greeted(text: str | None) -> bool:
    return _normalised_text(text) in _GREETINGS


_SICKNESS_WORDS = (
    "sick",
    "unwell",
    "dying",
    "died",
    "injured",
    "bleeding",
    "cannot stand",
    "can't stand",
    "cant stand",
    "breathe",
    "breathing",
    "calving",
    "giving birth",
    "not eating",
    "weak",
    "fever",
    "swollen",
    "swelling",
    "lame",
    "limping",
    "diarrhea",
    "diarrhoea",
    "seizure",
    "unconscious",
    "emergency",
)


def sickness_tap_can_continue(button_id: str | None) -> bool:
    if button_id is None:
        return False
    if button_id == "report_sickness":
        return True
    return button_id.startswith(_SICKNESS_TAP_PREFIXES)


def message_looks_like_sickness(text: str | None) -> bool:
    if text is None:
        return False
    lowered = text.lower()
    return any(word in lowered for word in _SICKNESS_WORDS)


def sickness_flow_is_active(*, session: Session | None, user: WhatsAppUser) -> bool:
    if session is None:
        return False
    from app.assistant.state import get_active_state

    state = get_active_state(session=session, user=user)
    return state is not None and state.flow == "report_sickness"


def chat_can_continue_before_terms(
    *, session: Session | None, user: WhatsAppUser, text: str | None
) -> bool:
    return sickness_flow_is_active(
        session=session, user=user
    ) or message_looks_like_sickness(text)


def prompt_for_terms_if_sickness_is_not_active(
    *, session: Session, user: WhatsAppUser
) -> None:
    if farmer_needs_current_terms(user) and not sickness_flow_is_active(
        session=session, user=user
    ):
        send_terms_prompt(session=session, user=user)


def record_terms_acceptance(*, session: Session, user: WhatsAppUser) -> None:
    user.consented_at = datetime.now(timezone.utc)
    user.consent_version = CURRENT_TERMS_VERSION
    session.add(user)
    session.commit()
    session.refresh(user)


def send_terms_prompt(
    *, session: Session, user: WhatsAppUser, form_not_saved: bool = False
) -> None:
    send_buttons(
        session=session,
        user=user,
        text=FORM_NOT_SAVED_PROMPT if form_not_saved else TERMS_PROMPT,
        buttons=[TERMS_AGREE_BUTTON],
    )


def accept_terms_and_confirm(*, session: Session, user: WhatsAppUser) -> None:
    record_terms_acceptance(session=session, user=user)
    menu_sent = False
    try:
        menu_sent = send_main_menu(phone=user.phone, body=TERMS_ACCEPTED_MESSAGE)
    except Exception:
        logger.exception("[Terms] Menu send failed after the farmer agreed.")
        menu_sent = False
    if menu_sent:
        save_message(
            session=session,
            user=user,
            role="assistant",
            content=f"[Menu sent] {TERMS_ACCEPTED_MESSAGE}",
        )
        return
    send_text(session=session, user=user, text=TERMS_ACCEPTED_MESSAGE)
