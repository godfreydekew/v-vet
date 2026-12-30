"""Record a farmer's WhatsApp request to delete their data.

This only saves the request and tells the farmer. It does not delete the
farmer, their animals, messages, or photos.
"""

import string

from sqlmodel import Session, col, select

from app.assistant.messaging import send_buttons, send_text
from app.models.data_deletion_request import DataDeletionRequest
from app.models.whatsapp import WhatsAppUser

DELETE_REQUEST_ID = "delete_request"
DELETE_CONFIRM_ID = "delete_confirm"
DELETE_CANCEL_ID = "delete_cancel"

DELETE_BUTTON_IDS = {DELETE_REQUEST_ID, DELETE_CONFIRM_ID, DELETE_CANCEL_ID}

CONFIRM_BUTTONS = [
    {"id": DELETE_CONFIRM_ID, "title": "Yes, request it"},
    {"id": DELETE_CANCEL_ID, "title": "Keep my data"},
]

CONFIRM_PROMPT = (
    "Do you want to ask V-Vet to delete your details and your animals' records?\n\n"
    "Nothing is deleted yet. Tap *Yes, request it* to send the request, "
    "or *Keep my data* to cancel.\n\n"
    "You can also email info@vvet.org."
)
REQUEST_SAVED_MESSAGE = (
    "Your deletion request is saved. Your records stay until we finish the request. "
    "We will reply on this number. You can also email info@vvet.org."
)
REQUEST_ALREADY_SAVED_MESSAGE = (
    "You already have a deletion request waiting. Your records stay until we finish it."
)
REQUEST_CANCELLED_MESSAGE = "Okay. Nothing was changed."

_DELETE_PHRASES = {
    "delete my data",
    "delete my information",
    "delete my account",
    "delete my details",
    "please delete my data",
    "i want to delete my data",
    "i want my data deleted",
}
_CONFIRM_PHRASES = {
    "yes request deletion",
    "yes delete my data",
    "request deletion",
}
_CANCEL_PHRASES = {
    "no keep my data",
    "keep my data",
    "cancel deletion",
    "cancel deletion request",
}


def _normalised_text(text: str | None) -> str:
    if text is None:
        return ""
    return text.lower().strip(string.punctuation + string.whitespace)


def message_asks_to_delete(text: str | None) -> bool:
    return _normalised_text(text) in _DELETE_PHRASES


def message_confirms_deletion(text: str | None) -> bool:
    return _normalised_text(text) in _CONFIRM_PHRASES


def message_cancels_deletion(text: str | None) -> bool:
    return _normalised_text(text) in _CANCEL_PHRASES


def handle_deletion_text(
    *, session: Session, user: WhatsAppUser, text: str | None
) -> bool:
    """Handle a typed deletion request. Returns True when the message was handled."""
    if message_asks_to_delete(text):
        start_deletion_request(session=session, user=user)
        return True
    if message_confirms_deletion(text):
        confirm_deletion_request(session=session, user=user)
        return True
    if message_cancels_deletion(text):
        cancel_deletion_request(session=session, user=user)
        return True
    return False


def handle_deletion_tap(
    *, session: Session, user: WhatsAppUser, button_id: str | None
) -> bool:
    """Handle a deletion menu or confirm tap. Returns True when the tap was handled."""
    if button_id == DELETE_REQUEST_ID:
        start_deletion_request(session=session, user=user)
        return True
    if button_id == DELETE_CONFIRM_ID:
        confirm_deletion_request(session=session, user=user)
        return True
    if button_id == DELETE_CANCEL_ID:
        cancel_deletion_request(session=session, user=user)
        return True
    return False


def start_deletion_request(*, session: Session, user: WhatsAppUser) -> None:
    if _pending_request(session=session, user=user) is not None:
        send_text(session=session, user=user, text=REQUEST_ALREADY_SAVED_MESSAGE)
        return
    send_buttons(
        session=session,
        user=user,
        text=CONFIRM_PROMPT,
        buttons=CONFIRM_BUTTONS,
    )


def confirm_deletion_request(*, session: Session, user: WhatsAppUser) -> None:
    if _pending_request(session=session, user=user) is not None:
        send_text(session=session, user=user, text=REQUEST_ALREADY_SAVED_MESSAGE)
        return

    request = DataDeletionRequest(
        whatsapp_user_id=user.id,
        phone=user.phone,
        status="pending",
    )
    session.add(request)
    session.commit()
    send_text(session=session, user=user, text=REQUEST_SAVED_MESSAGE)


def cancel_deletion_request(*, session: Session, user: WhatsAppUser) -> None:
    send_text(session=session, user=user, text=REQUEST_CANCELLED_MESSAGE)


def list_pending_deletion_requests(*, session: Session) -> list[DataDeletionRequest]:
    return list(
        session.exec(
            select(DataDeletionRequest)
            .where(col(DataDeletionRequest.status) == "pending")
            .order_by(col(DataDeletionRequest.requested_at).desc())
        ).all()
    )


def _pending_request(
    *, session: Session, user: WhatsAppUser
) -> DataDeletionRequest | None:
    return session.exec(
        select(DataDeletionRequest)
        .where(col(DataDeletionRequest.whatsapp_user_id) == user.id)
        .where(col(DataDeletionRequest.status) == "pending")
    ).first()
