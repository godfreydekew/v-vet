"""Reporting a sick animal through the farmer agent's tools, against a real database.

Each test runs inside a transaction that is rolled back afterwards, so no rows are left behind.
WhatsApp sends are replaced with fakes.

After the farmer chooses the animal, V-Vet asks what is wrong. The description is saved
with the report, and the final urgency cannot drop below an earlier warning.
"""

import uuid
from collections.abc import Generator
from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

from app.assistant.farmer import tools
from app.assistant.farmer.context import build_farmer_context
from app.assistant.state import get_active_state
from app.core.db import engine
from app.crud import get_or_create_default_farm
from app.flows import FLOW_REGISTRY, report_sickness, report_sickness_context
from app.flows.report_sickness_context import TriageContextFlow
from app.flows.triage_context_questions import BASIC_CONTEXT_QUESTIONS
from app.models import HealthObservation, Livestock, User
from app.models.conversation_state import ConversationState
from app.models.whatsapp import WhatsAppUser

OK_RESPONSE = SimpleNamespace(status_code=200, text="")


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
def fake_sends(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    recorded = SimpleNamespace(texts=[], question_send_ok=True)

    def fake_text(*, phone, text):  # noqa: ARG001
        recorded.texts.append(text)
        return OK_RESPONSE

    def fake_question(**kwargs):  # noqa: ARG001
        if not recorded.question_send_ok:
            return SimpleNamespace(status_code=500, text="failed")
        return OK_RESPONSE

    monkeypatch.setattr(
        report_sickness, "send_interactive_animal_list", lambda **kwargs: True
    )
    monkeypatch.setattr(report_sickness_context, "send_whatsapp_message", fake_text)
    monkeypatch.setattr(report_sickness_context, "send_list_message", fake_question)
    monkeypatch.setattr(report_sickness_context, "send_reply_buttons", fake_question)
    return recorded


@pytest.fixture
def farmer_and_cow(session: Session) -> tuple[WhatsAppUser, Livestock]:
    web_user = User(
        email=None, hashed_password="x", full_name="Tendai", district="Harare"
    )
    session.add(web_user)
    session.commit()
    farmer = WhatsAppUser(
        phone="2637" + uuid.uuid4().hex[:8],
        hashed_password="x",
        district="Harare",
        is_fully_onboarded=True,
        linked_user_id=web_user.id,
    )
    session.add(farmer)
    farm = get_or_create_default_farm(session=session, user_id=web_user.id)
    cow = Livestock(
        farm_id=farm.id, name="Bessie", tag_number="HAR-ABC-24-0001", gender="female"
    )
    session.add(cow)
    session.commit()
    session.refresh(farmer)
    session.refresh(cow)
    return farmer, cow


def _states(session: Session, farmer: WhatsAppUser) -> list[ConversationState]:
    return list(
        session.exec(
            select(ConversationState).where(
                ConversationState.whatsapp_user_id == farmer.id
            )
        ).all()
    )


def _choose_animal(session: Session, farmer: WhatsAppUser, cow: Livestock) -> str:
    tools.run_tool(
        session=session,
        user=farmer,
        name="start_flow",
        arguments={"flow": "report_sickness"},
    )
    return FLOW_REGISTRY["report_sickness"].handle_selection(
        str(cow.id), farmer, session
    )


def _answer_every_question(
    session: Session,
    farmer: WhatsAppUser,
    *,
    progression: str | None = None,
) -> str:
    """Tap the first option on each follow-up question (and Done on the multi-select one)."""
    triage = TriageContextFlow()
    completed = None
    for question in BASIC_CONTEXT_QUESTIONS:
        option_id = question.options[0].id
        if question.id == "progression" and progression is not None:
            option_id = progression
        taps = [f"ctx_{question.id}::{option_id}"]
        if question.multi_select:
            taps.append(f"ctx_{question.id}::__done__")
        for tap in taps:
            _, completed = triage.handle_answer(
                row_id=tap, phone=farmer.phone, user=farmer, session=session
            )
    assert completed is not None
    return triage.complete_and_record(
        triage_session=completed, user=farmer, session=session
    )


def test_each_step_is_tracked_until_the_report_is_recorded(
    session,
    farmer_and_cow,
    fake_sends,  # noqa: ARG001
) -> None:
    farmer, cow = farmer_and_cow

    assert (
        tools.run_tool(
            session=session,
            user=farmer,
            name="start_flow",
            arguments={"flow": "report_sickness"},
        )["status"]
        == "started"
    )
    [state] = _states(session, farmer)
    assert (state.flow, state.step) == ("report_sickness", "pick_animal")
    assert "V-Vet asked the farmer which animal is sick" in build_farmer_context(
        session=session, user=farmer
    )

    reply = FLOW_REGISTRY["report_sickness"].handle_selection(
        str(cow.id), farmer, session
    )
    assert "what is wrong with Bessie" in reply
    [state] = _states(session, farmer)
    assert state.step == "describe_symptoms"
    assert state.data == {"animal_id": str(cow.id), "animal_name": "Bessie"}
    assert "waiting for their description" in build_farmer_context(
        session=session, user=farmer
    )

    submitted = tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "coughing since yesterday"},
    )
    assert submitted["status"] == "submitted"
    [state] = _states(session, farmer)
    assert state.step == "questions"
    assert "answering V-Vet's follow-up questions" in build_farmer_context(
        session=session, user=farmer
    )

    reply = _answer_every_question(session, farmer)
    assert "Bessie" in reply
    assert "coughing since yesterday" in reply
    [state] = _states(session, farmer)
    assert (state.step, state.status) == ("done", "completed")
    assert state.data["urgency_level"]
    observation = session.get(
        HealthObservation, uuid.UUID(state.data["observation_id"])
    )
    assert observation is not None and observation.livestock_id == cow.id
    assert observation.symptoms == "coughing since yesterday"
    assert "Nothing in progress." in build_farmer_context(session=session, user=farmer)


def test_symptoms_are_refused_before_an_animal_is_chosen(
    session,
    farmer_and_cow,
    fake_sends,  # noqa: ARG001
) -> None:
    farmer, _ = farmer_and_cow
    tools.run_tool(
        session=session,
        user=farmer,
        name="start_flow",
        arguments={"flow": "report_sickness"},
    )

    result = tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "coughing"},
    )

    assert result["status"] == "error"
    [state] = _states(session, farmer)
    assert state.step == "pick_animal"


def test_danger_description_stays_emergency_after_mild_answers(
    session,
    farmer_and_cow,
    fake_sends,  # noqa: ARG001
) -> None:
    farmer, cow = farmer_and_cow
    _choose_animal(session, farmer, cow)

    submitted = tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "cannot stand and struggling to breathe"},
    )
    assert submitted["status"] == "submitted"
    [state] = _states(session, farmer)
    observation = session.get(
        HealthObservation, uuid.UUID(state.data["observation_id"])
    )

    assert (state.step, state.status) == ("done", "completed")
    assert state.data["urgency_level"] == "Emergency"
    assert observation is not None
    assert observation.symptoms == "cannot stand and struggling to breathe"
    assert any("CRITICAL ALERT" in text for text in fake_sends.texts)


def test_getting_worse_and_not_eating_is_not_saved_as_routine(
    session,
    farmer_and_cow,
    fake_sends,  # noqa: ARG001
) -> None:
    farmer, cow = farmer_and_cow
    _choose_animal(session, farmer, cow)
    tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "not eating and weak"},
    )

    _answer_every_question(session, farmer, progression="worse")
    [state] = _states(session, farmer)

    assert state.data["urgency_level"] == "Urgent"


def test_choosing_an_animal_discards_an_open_questionnaire(
    session,
    farmer_and_cow,
    fake_sends,  # noqa: ARG001
) -> None:
    farmer, cow = farmer_and_cow
    _choose_animal(session, farmer, cow)
    tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "coughing"},
    )
    [state] = _states(session, farmer)
    assert state.step == "questions"

    tools.run_tool(
        session=session,
        user=farmer,
        name="start_flow",
        arguments={"flow": "report_sickness"},
    )
    FLOW_REGISTRY["report_sickness"].handle_selection(str(cow.id), farmer, session)

    sent, completed = TriageContextFlow().handle_answer(
        row_id="ctx_onset_time::today",
        phone=farmer.phone,
        user=farmer,
        session=session,
    )
    state = get_active_state(session=session, user=farmer)
    assert sent is False
    assert completed is None
    assert state is not None
    assert state.step == "describe_symptoms"


def test_failed_first_question_keeps_waiting_for_the_description(
    session, farmer_and_cow, fake_sends
) -> None:
    farmer, cow = farmer_and_cow
    _choose_animal(session, farmer, cow)
    fake_sends.question_send_ok = False

    submitted = tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "coughing"},
    )

    assert submitted["status"] == "error"
    [state] = _states(session, farmer)
    assert state.step == "describe_symptoms"


def test_typed_danger_during_questions_records_the_emergency(
    session,
    farmer_and_cow,
    fake_sends,  # noqa: ARG001
) -> None:
    farmer, cow = farmer_and_cow
    _choose_animal(session, farmer, cow)
    tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "coughing"},
    )

    reply = TriageContextFlow().note_follow_up_text(
        user=farmer,
        session=session,
        text="cannot stand and struggling to breathe",
    )
    [state] = _states(session, farmer)
    observation = session.get(
        HealthObservation, uuid.UUID(state.data["observation_id"])
    )

    assert reply is not None and "CRITICAL ALERT" in reply
    assert (state.step, state.status) == ("done", "completed")
    assert state.data["urgency_level"] == "Emergency"
    assert observation is not None
    assert "cannot stand and struggling to breathe" in observation.symptoms


def test_typed_urgent_warning_during_questions_is_kept(
    session,
    farmer_and_cow,
    fake_sends,  # noqa: ARG001
) -> None:
    farmer, cow = farmer_and_cow
    _choose_animal(session, farmer, cow)
    tools.run_tool(
        session=session,
        user=farmer,
        name="submit_symptoms",
        arguments={"symptoms": "coughing"},
    )

    reply = TriageContextFlow().note_follow_up_text(
        user=farmer,
        session=session,
        text="fever",
    )
    _answer_every_question(session, farmer, progression="better")
    [state] = _states(session, farmer)
    observation = session.get(
        HealthObservation, uuid.UUID(state.data["observation_id"])
    )

    assert reply is None
    assert state.data["urgency_level"] == "Urgent"
    assert observation is not None
    assert "fever" in observation.symptoms
