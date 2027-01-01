"""WhatsApp deletion requests are saved. They do not delete farmer records."""

from collections.abc import Generator
from types import SimpleNamespace

import pytest
from sqlmodel import Session, col, select

from app.core.db import engine
from app.models.data_deletion_request import DataDeletionRequest
from app.models.whatsapp import WhatsAppUser
from app.services import deletion_requests

PHONE = "263771234567"


@pytest.fixture
def session() -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    db_session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield db_session
    db_session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    recorded = SimpleNamespace(texts=[], buttons=[])

    def fake_send_text(*, session, user, text):  # noqa: ARG001
        recorded.texts.append(text)

    def fake_send_buttons(*, session, user, text, buttons):  # noqa: ARG001
        recorded.buttons.append({"text": text, "buttons": buttons})

    monkeypatch.setattr(deletion_requests, "send_text", fake_send_text)
    monkeypatch.setattr(deletion_requests, "send_buttons", fake_send_buttons)
    return recorded


def _farmer(session: Session) -> WhatsAppUser:
    user = WhatsAppUser(
        phone=PHONE,
        hashed_password="x",
        is_fully_onboarded=True,
        full_name="Tendai Moyo",
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def test_delete_phrases_are_recognised() -> None:
    assert deletion_requests.message_asks_to_delete("Delete my data")
    assert deletion_requests.message_asks_to_delete("please delete my data!")
    assert not deletion_requests.message_asks_to_delete("How do I register an animal?")
    assert not deletion_requests.message_asks_to_delete("delete")


def test_asking_to_delete_sends_a_confirm_prompt(
    session: Session, sent: SimpleNamespace
) -> None:
    user = _farmer(session)

    assert deletion_requests.handle_deletion_text(
        session=session, user=user, text="delete my data"
    )

    assert sent.texts == []
    assert sent.buttons[0]["text"] == deletion_requests.CONFIRM_PROMPT
    assert sent.buttons[0]["buttons"] == deletion_requests.CONFIRM_BUTTONS
    assert (
        session.exec(
            select(DataDeletionRequest).where(
                col(DataDeletionRequest.whatsapp_user_id) == user.id
            )
        ).first()
        is None
    )


def test_confirming_saves_a_request_and_keeps_the_farmer(
    session: Session, sent: SimpleNamespace
) -> None:
    user = _farmer(session)

    deletion_requests.confirm_deletion_request(session=session, user=user)

    saved = session.exec(
        select(DataDeletionRequest).where(
            col(DataDeletionRequest.whatsapp_user_id) == user.id
        )
    ).first()
    still_there = session.get(WhatsAppUser, user.id)

    assert saved is not None
    assert saved.status == "pending"
    assert saved.phone == PHONE
    assert still_there is not None
    assert still_there.full_name == "Tendai Moyo"
    assert sent.texts == [deletion_requests.REQUEST_SAVED_MESSAGE]


def test_a_second_confirm_does_not_create_another_request(
    session: Session, sent: SimpleNamespace
) -> None:
    user = _farmer(session)

    deletion_requests.confirm_deletion_request(session=session, user=user)
    deletion_requests.confirm_deletion_request(session=session, user=user)

    requests = session.exec(
        select(DataDeletionRequest).where(
            col(DataDeletionRequest.whatsapp_user_id) == user.id
        )
    ).all()

    assert len(requests) == 1
    assert sent.texts[-1] == deletion_requests.REQUEST_ALREADY_SAVED_MESSAGE


def test_cancelling_does_not_save_a_request(
    session: Session, sent: SimpleNamespace
) -> None:
    user = _farmer(session)

    assert deletion_requests.handle_deletion_tap(
        session=session, user=user, button_id=deletion_requests.DELETE_CANCEL_ID
    )

    assert (
        session.exec(
            select(DataDeletionRequest).where(
                col(DataDeletionRequest.whatsapp_user_id) == user.id
            )
        ).first()
        is None
    )
    assert sent.texts == [deletion_requests.REQUEST_CANCELLED_MESSAGE]
    assert session.get(WhatsAppUser, user.id) is not None
