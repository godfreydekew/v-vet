import logging
from datetime import datetime, timezone

from pydantic import ValidationError
from sqlmodel import Session

from app.flows.base import BaseFlow
from app.models.flows import OnboardingForm
from app.models.whatsapp import WhatsAppUser
from app.services.terms import CURRENT_TERMS_VERSION
from app.services.whatsapp.client import send_flow_message, send_whatsapp_message
from app.services.whatsapp.menu import send_main_menu

logger = logging.getLogger(__name__)

# Kept so existing tests and saved records still talk about the accepted version.
CONSENT_VERSION = CURRENT_TERMS_VERSION

FORM_INVALID_MESSAGE = "Sorry, some details in the form were missing. Please reply *yes* to open the form again."
CONSENT_REQUIRED_MESSAGE = (
    "Please open the form again and tick the box to agree to V-Vet's terms of service. "
    "Reply *yes* to open the form."
)
START_BODY = (
    "Let's get your farm set up.\n\n"
    "We will save your details and your animals' records so V-Vet can help you. "
    "You can ask us to delete this information at any time. "
    "The form asks you to agree to the terms of service before we save anything."
)


def farmer_agreed_to_store_data(value: object) -> bool:
    if value is True or value == 1:
        return True
    if isinstance(value, str) and value.strip().lower() in {"true", "1", "yes"}:
        return True
    return False


class OnboardingFlow(BaseFlow):
    flow_id = "onboarding"

    def start(
        self,
        phone: str,
        user: WhatsAppUser,
        session: Session,
        message: str | None = None,
    ) -> bool:  # noqa: ARG002
        from app.core.config import settings

        if not settings.FLOW_ID_ONBOARDING:
            logger.warning(
                "[OnboardingFlow] FLOW_ID_ONBOARDING not configured — sending fallback text."
            )
            response = send_whatsapp_message(
                phone=phone,
                text="Registration is being set up, please try again shortly.",
            )
            return response.status_code == 200

        response = send_flow_message(
            phone=phone,
            flow_id=settings.FLOW_ID_ONBOARDING,
            flow_token=self.flow_id,
            body=START_BODY,
            cta="Join V-Vet",
            screen="ONBOARDING",
        )
        return response.status_code == 200

    def handle(self, data: dict, user: WhatsAppUser, session: Session) -> str:
        from app.crud import complete_onboarding

        if not farmer_agreed_to_store_data(data.get("consent")):
            return CONSENT_REQUIRED_MESSAGE

        try:
            form = OnboardingForm.model_validate(data)
        except ValidationError as error:
            logger.warning(
                "[OnboardingFlow] Invalid form from %s: %s", user.phone, error
            )
            return FORM_INVALID_MESSAGE

        user.full_name = form.full_name
        user.district = form.district
        user.preferred_language = form.preferred_language
        user.main_goal = form.main_goal
        if form.animal_count is not None:
            user.animal_count = form.animal_count
        user.consented_at = datetime.now(timezone.utc)
        user.consent_version = CONSENT_VERSION
        session.add(user)
        session.commit()
        session.refresh(user)

        user = complete_onboarding(session=session, user=user)

        name = user.full_name or "there"
        welcome = (
            f"🎉 You're all set, {name}! Welcome to V-Vet.\n\n"
            "Tap *View Menu* below to register your first animal or see "
            "everything V-Vet can do."
        )
        menu_sent = send_main_menu(phone=user.phone, body=welcome)
        if menu_sent:
            return ""
        return welcome
