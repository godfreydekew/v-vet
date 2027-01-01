import logging
import string
from pathlib import Path
from typing import Any

from sqlmodel import Session

from app.assistant.client import ChatMessage, generate_with_tools
from app.assistant.farmer.context import build_farmer_context
from app.assistant.farmer.tools import TOOLS, run_tool
from app.assistant.messaging import save_message, send_text
from app.assistant.state import get_active_state
from app.crud import get_conversation_history
from app.models.whatsapp import IncomingMessage, WhatsAppUser
from app.services.whatsapp.menu import send_main_menu

logger = logging.getLogger(__name__)

_FARMER_DIR = Path(__file__).parent
_ASSISTANT_DIR = _FARMER_DIR.parent

# Read once when the server starts; editing these files needs a restart.
_FACT_SHEET = (_ASSISTANT_DIR / "knowledge" / "vvet_facts.md").read_text(
    encoding="utf-8"
)
_JD_TEMPLATE = (
    _ASSISTANT_DIR / "knowledge" / "january_disease_theileriosis.md"
).read_text(encoding="utf-8")
_PROMPT_TEMPLATE = (_FARMER_DIR / "prompt.md").read_text(encoding="utf-8")

FARMER_INSTRUCTIONS = _PROMPT_TEMPLATE.replace("{fact_sheet}", _FACT_SHEET).replace(
    "{january_disease_theileriosis}", _JD_TEMPLATE
)

_HISTORY_LIMIT = 20

FAILED_MESSAGE = "Sorry, something went wrong on my side. Please try again in a moment."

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
_SHONA_GREETINGS = {"mhoro", "makadii", "mangwanani", "masikati", "manheru"}
_NDEBELE_GREETINGS = {"sawubona", "salibonani", "livukile"}
_MENU_GREETINGS = {
    "english": "Hi{name}. Tap *View Menu* below.",
    "shona": "Mhoro{name}. Dzvanya *View Menu* pazasi.",
    "ndebele": "Sawubona{name}. Thepha *View Menu* ngezansi.",
}


def handle_farmer_message(
    *, session: Session, user: WhatsAppUser, message: IncomingMessage
) -> None:
    """Reply to a text (or transcribed voice) message from an onboarded farmer."""
    save_message(session=session, user=user, role="farmer", content=message.text or "")

    from app.services.deletion_requests import handle_deletion_text

    if handle_deletion_text(session=session, user=user, text=message.text):
        return

    if _send_greeting_menu(session=session, user=user, text=message.text):
        return

    if message.text and session is not None:
        from app.flows.report_sickness_context import TriageContextFlow

        emergency_reply = TriageContextFlow().note_follow_up_text(
            user=user, session=session, text=message.text
        )
        if emergency_reply:
            send_text(session=session, user=user, text=emergency_reply)
            return

    system_prompt = (
        FARMER_INSTRUCTIONS + "\n\n" + build_farmer_context(session=session, user=user)
    )
    history = _load_history(session=session, user=user)

    def run_farmer_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return run_tool(session=session, user=user, name=name, arguments=arguments)

    try:
        reply = generate_with_tools(
            system_prompt=system_prompt,
            messages=history,
            tools=TOOLS,
            run_tool=run_farmer_tool,
        )
    except Exception:
        logger.exception("[FarmerAgent] Model call failed for %s", user.phone)
        reply = FAILED_MESSAGE

    if reply:
        send_text(session=session, user=user, text=reply)


def _normalised_text(text: str | None) -> str:
    if text is None:
        return ""
    return text.lower().strip(string.punctuation + string.whitespace)


def _greeting_language(*, user: WhatsAppUser, greeting: str) -> str:
    preferred = (user.preferred_language or "").strip().lower()
    if preferred in _MENU_GREETINGS:
        return preferred
    if greeting in _SHONA_GREETINGS:
        return "shona"
    if greeting in _NDEBELE_GREETINGS:
        return "ndebele"
    return "english"


def _greeting_menu_body(*, user: WhatsAppUser, greeting: str) -> str:
    language = _greeting_language(user=user, greeting=greeting)
    first_name = (user.full_name or "").strip().split(" ")[0]
    name = f" {first_name}" if first_name else ""
    return _MENU_GREETINGS[language].format(name=name)


def _send_greeting_menu(
    *, session: Session, user: WhatsAppUser, text: str | None
) -> bool:
    """A hello from a registered farmer always gets a short greeting and the menu."""
    greeting = _normalised_text(text)
    if greeting not in _GREETINGS:
        return False
    if session is not None and get_active_state(session=session, user=user) is not None:
        return False

    body = _greeting_menu_body(user=user, greeting=greeting)
    try:
        menu_sent = send_main_menu(phone=user.phone, body=body)
    except Exception:
        logger.exception("[FarmerAgent] Menu send failed for %s", user.phone)
        menu_sent = False
    if not menu_sent:
        return False
    save_message(
        session=session,
        user=user,
        role="assistant",
        content=f"[Menu sent] {body}",
    )
    return True


def _load_history(*, session: Session, user: WhatsAppUser) -> list[ChatMessage]:
    """The last messages in this chat, oldest first, including the one just received."""
    past_messages = get_conversation_history(
        session=session, phone=user.phone, limit=_HISTORY_LIMIT
    )
    history: list[ChatMessage] = []
    for past in past_messages:
        if past.role == "farmer":
            history.append({"role": "user", "content": past.content})
        else:
            history.append({"role": "assistant", "content": past.content})
    return history
