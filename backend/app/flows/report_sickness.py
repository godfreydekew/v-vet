import logging
import uuid

from sqlmodel import Session

from app.flows.animal_list import send_interactive_animal_list
from app.flows.base import BaseFlow
from app.models.conversation_state import ConversationState
from app.models.whatsapp import WhatsAppUser

logger = logging.getLogger(__name__)

# Steps stored in conversation_state.
STEP_PICK_ANIMAL = "pick_animal"
STEP_DESCRIBE_SYMPTOMS = "describe_symptoms"
STEP_QUESTIONS = "questions"
STEP_DONE = "done"


class ReportSicknessFlow(BaseFlow):
    flow_id = "report_sickness"

    def start(
        self,
        phone: str,
        user: WhatsAppUser,
        session: Session,
        message: str | None = None,
    ) -> bool:
        # The list shows 9 animals at a time, with a "Show more animals" row for the rest.
        sent = self.send_animal_list(
            phone=phone, user=user, session=session, message=message
        )
        if sent:
            self.start_tracking(session=session, user=user, step=STEP_PICK_ANIMAL)
        return sent

    def send_animal_list(
        self,
        *,
        phone: str,
        user: WhatsAppUser,
        session: Session,
        message: str | None = None,
    ) -> bool:
        return send_interactive_animal_list(
            phone=phone, user=user, session=session, intent="sickness", message=message
        )

    def show_more(
        self, *, offset: int, phone: str, user: WhatsAppUser, session: Session
    ) -> bool:
        """Send the next page of animals, triggered by the 'Show more animals' row."""
        return send_interactive_animal_list(
            phone=phone, user=user, session=session, intent="sickness", offset=offset
        )

    def handle(self, data: dict, user: WhatsAppUser, session: Session) -> str:
        raise NotImplementedError(
            "report_sickness uses an interactive list, not a WhatsApp Flow form — "
            "see handle_selection() instead."
        )

    def handle_selection(
        self, animal_id: str, user: WhatsAppUser, session: Session
    ) -> str:
        """Process the farmer tapping an animal in the list sent by start() / show_more().

        For now this goes straight to the follow-up questions, skipping the step where the
        farmer describes the symptoms. The questions send their own message, so an empty
        string is returned when they started.
        """
        from app.crud import get_livestock_by_id_for_user
        from app.flows.report_sickness_context import TriageContextFlow

        try:
            parsed_id = uuid.UUID(animal_id)
        except ValueError:
            return (
                "Sorry, I couldn't find that animal. Please send 'menu' and try again."
            )

        animal = (
            get_livestock_by_id_for_user(
                session=session, user_id=user.linked_user_id, livestock_id=parsed_id
            )
            if user.linked_user_id
            else None
        )
        if animal is None:
            return (
                "Sorry, I couldn't find that animal. Please send 'menu' and try again."
            )

        animal_name = animal.name or animal.tag_number
        self.record_step(
            session=session,
            user=user,
            step=STEP_QUESTIONS,
            data={"animal_id": str(animal.id), "animal_name": animal_name},
        )
        sent = TriageContextFlow().start(
            phone=user.phone,
            user=user,
            session=session,
            livestock_id=animal.id,
        )
        if not sent:
            return "Sorry, I couldn't start the questions about this animal. Please send 'menu' and try again."
        return ""

    def submit_symptoms(
        self, *, session: Session, user: WhatsAppUser, symptoms: str
    ) -> str | None:
        """Hand the farmer's description to the sickness check, once the sick animal is chosen.

        The sickness check sends its own message: urgent advice, or the first follow-up question.
        Returns None when that happened, otherwise the reason it couldn't.
        """
        from app.assistant.state import get_active_state
        from app.flows.report_sickness_context import TriageContextFlow

        state = get_active_state(session=session, user=user)
        if (
            state is None
            or state.flow != self.flow_id
            or state.step != STEP_DESCRIBE_SYMPTOMS
        ):
            return "V-Vet isn't waiting for symptoms right now."
        if not symptoms.strip():
            return "The symptoms were empty."

        sent = TriageContextFlow().start(
            phone=user.phone,
            user=user,
            session=session,
            livestock_id=uuid.UUID(state.data["animal_id"]),
            problem_description=symptoms.strip(),
        )
        if not sent:
            return "The symptoms could not be processed."
        return None

    def describe(self, state: ConversationState) -> str:
        animal_name = state.data.get("animal_name", "the animal")
        if state.step == STEP_DESCRIBE_SYMPTOMS:
            return (
                f"Reporting a sick animal ({animal_name}): V-Vet asked the farmer to describe the "
                "symptoms and is waiting for their description."
            )
        if state.step == STEP_QUESTIONS:
            return (
                f"Reporting a sick animal ({animal_name}): the symptoms are saved and the farmer is "
                "answering V-Vet's follow-up questions by tapping the options on the latest question."
            )
        return (
            "Reporting a sick animal: V-Vet asked the farmer which animal is sick, "
            "and they haven't chosen yet."
        )
