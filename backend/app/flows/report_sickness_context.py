import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, select

from app.flows.report_sickness import STEP_DONE, STEP_QUESTIONS, ReportSicknessFlow
from app.flows.triage_context_questions import (
    BASIC_CONTEXT_QUESTIONS,
    Question,
    get_question,
    next_question,
)
from app.models.triage_session import TriageSession
from app.models.whatsapp import WhatsAppUser
from app.services.whatsapp.client import (
    send_list_message,
    send_reply_buttons,
    send_whatsapp_message,
)

logger = logging.getLogger(__name__)

# The questions and final recording are steps of the report_sickness flow, so they
# are recorded against it in conversation_state.
_SICKNESS_FLOW = ReportSicknessFlow()

_ROW_PREFIX = "ctx_"
_DONE_OPTION_ID = "__done__"


class TriageContextFlow:
    def start(
        self,
        *,
        phone: str,
        user: WhatsAppUser,
        session: Session,
        livestock_id: uuid.UUID,
        problem_description: str | None = None,
    ) -> bool:
        """Start the follow-up questions for the sick animal.

        The farmer's description is saved first and checked straight away, so an
        earlier warning cannot be lowered by the later tap answers.
        """
        from app.services.triage import evaluate_triage

        self.discard_open_sessions(user=user, session=session)

        answers: dict = {}
        earlier = None
        if problem_description:
            answers["problem_description"] = problem_description
            earlier = evaluate_triage(symptoms=problem_description)
            answers.update(self._earlier_warning_fields(earlier))

        # A danger description is recorded straight away. Waiting for the tap
        # questions would hide the urgent advice and could lose the report.
        if earlier is not None and earlier.urgency_level == "Emergency":
            reply = self._finalize(
                user=user,
                session=session,
                livestock_id=livestock_id,
                answers=answers,
                danger_flags=list(earlier.danger_flags),
                is_emergency_exit=True,
            )
            return self._send_text(phone=phone, text=reply)

        triage_session = TriageSession(
            whatsapp_user_id=user.id,
            livestock_id=livestock_id,
            current_question_id=BASIC_CONTEXT_QUESTIONS[0].id,
            answers=answers,
        )
        session.add(triage_session)
        session.commit()

        sent = self._send_question(phone=phone, question=BASIC_CONTEXT_QUESTIONS[0])
        if not sent:
            session.delete(triage_session)
            session.commit()
            return False

        _SICKNESS_FLOW.record_step(
            session=session,
            user=user,
            step=STEP_QUESTIONS,
            data=dict(answers),
        )
        return True

    def handle_answer(
        self, *, row_id: str, phone: str, user: WhatsAppUser, session: Session
    ) -> tuple[bool, TriageSession | None]:
        """
        Processes a tapped option. Returns (message_sent, completed_session).
        completed_session is only set on the turn the questionnaire finishes,
        so the caller knows when to hand off to final triage recording.
        """
        from app.assistant.state import get_active_state

        state = get_active_state(session=session, user=user)
        if (
            state is None
            or state.flow != _SICKNESS_FLOW.flow_id
            or state.step != STEP_QUESTIONS
        ):
            return False, None

        triage_session = self._get_open_session(user=user, session=session)
        if triage_session is None or not row_id.startswith(_ROW_PREFIX):
            return False, None

        question = get_question(triage_session.current_question_id or "")
        if question is None:
            return False, None

        parsed = self._parse_row_id(row_id)
        if parsed is None:
            return False, None
        question_id, option_id = parsed
        if question_id != question.id:
            # Stale tap from an earlier (already-advanced) question — ignore.
            return False, None

        if question.multi_select:
            return self._handle_multi_select_tap(
                triage_session=triage_session,
                question=question,
                option_id=option_id,
                phone=phone,
                session=session,
            )

        self._record_answer(triage_session, question.id, option_id, session=session)
        return self._advance(
            triage_session=triage_session, phone=phone, session=session
        )

    # ------------------------------------------------------------------

    def _handle_multi_select_tap(
        self,
        *,
        triage_session: TriageSession,
        question: Question,
        option_id: str,
        phone: str,
        session: Session,
    ) -> tuple[bool, TriageSession | None]:
        if option_id == _DONE_OPTION_ID:
            return self._advance(
                triage_session=triage_session, phone=phone, session=session
            )

        selected: list[str] = list(triage_session.answers.get(question.id, []))
        if option_id not in selected:
            selected.append(option_id)
        self._record_answer(triage_session, question.id, selected, session=session)

        remaining = [o for o in question.options if o.id not in selected]
        sent = self._send_question(
            phone=phone, question=question, remaining_options=remaining
        )
        return sent, None

    def _advance(
        self, *, triage_session: TriageSession, phone: str, session: Session
    ) -> tuple[bool, TriageSession | None]:
        upcoming = next_question(triage_session.current_question_id)
        if upcoming is None:
            triage_session.current_question_id = None
            triage_session.is_completed = True
            session.add(triage_session)
            session.commit()
            return True, triage_session

        triage_session.current_question_id = upcoming.id
        session.add(triage_session)
        session.commit()

        sent = self._send_question(phone=phone, question=upcoming)
        return sent, None

    def _record_answer(
        self,
        triage_session: TriageSession,
        question_id: str,
        value: object,
        *,
        session: Session,
    ) -> None:
        # Reassign so SQLAlchemy detects the JSON column changed.
        answers = dict(triage_session.answers)
        answers[question_id] = value
        triage_session.answers = answers

        # Commit here rather than leaving it to the caller: each WhatsApp tap
        # is a separate webhook request with its own DB session, so an answer
        # that isn't durably saved before this request ends is lost the
        # moment the next tap re-fetches TriageSession from a fresh session.
        session.add(triage_session)
        session.commit()

    def _send_question(
        self,
        *,
        phone: str,
        question: Question,
        remaining_options: list[object] | None = None,
    ) -> bool:
        options = (
            remaining_options if remaining_options is not None else question.options
        )

        if question.multi_select:
            rows = [
                {"id": f"{_ROW_PREFIX}{question.id}::{o.id}", "title": o.title[:24]}
                for o in options
            ]
            rows.insert(
                0,
                {
                    "id": f"{_ROW_PREFIX}{question.id}::{_DONE_OPTION_ID}",
                    "title": "Done — that's everything",
                },
            )
            response = send_list_message(
                phone=phone,
                body=question.prompt,
                button_label="Select",
                sections=[{"title": "Select all that apply", "rows": rows}],
            )
            return response.status_code == 200

        if question.uses_list:
            rows = [
                {"id": f"{_ROW_PREFIX}{question.id}::{o.id}", "title": o.title[:24]}
                for o in question.options
            ]
            response = send_list_message(
                phone=phone,
                body=question.prompt,
                button_label="Select",
                sections=[{"title": "Choose one", "rows": rows}],
            )
            return response.status_code == 200

        buttons = [
            {"id": f"{_ROW_PREFIX}{question.id}::{o.id}", "title": o.title[:20]}
            for o in question.options
        ]
        response = send_reply_buttons(
            phone=phone, body=question.prompt, buttons=buttons
        )
        return response.status_code == 200

    def complete_and_record(
        self, *, triage_session: TriageSession, user: WhatsAppUser, session: Session
    ) -> str:
        """
        Once every question is answered, run triage and give the farmer a
        human-readable summary plus recommendation back.
        """
        return self._finalize(
            user=user,
            session=session,
            livestock_id=triage_session.livestock_id,
            answers=triage_session.answers,
            danger_flags=[],
            is_emergency_exit=False,
        )

    def _finalize(
        self,
        *,
        user: WhatsAppUser,
        session: Session,
        livestock_id: uuid.UUID,
        answers: dict,
        danger_flags: list[str],
        is_emergency_exit: bool,
    ) -> str:
        """
        Shared by the emergency early-exit (answers has only
        problem_description) and normal questionnaire completion (answers has
        all 5 basic-context fields). Runs triage, persists the
        HealthObservation and any VetRequest via record_sickness_report(),
        then schedules the outcome follow-up.
        """
        from app.crud import get_livestock_by_id_for_user
        from app.flows.triage_context_questions import (
            ONSET_TO_DURATION_DAYS,
            PROGRESSION_TO_TREND,
        )
        from app.services.sickness import record_sickness_report
        from app.services.triage import TriageResult

        animal = (
            get_livestock_by_id_for_user(
                session=session, user_id=user.linked_user_id, livestock_id=livestock_id
            )
            if user.linked_user_id
            else None
        )
        if animal is None:
            _SICKNESS_FLOW.record_step(
                session=session, user=user, step=STEP_QUESTIONS, close_as="failed"
            )
            return "Sorry, something went wrong finding that animal. Please send 'menu' and try reporting again."

        symptoms = answers.get("problem_description") or "No description given."
        onset = answers.get("onset_time")
        progression = answers.get("progression")
        earlier_flags = list(answers.get("earlier_danger_flags") or [])
        combined_flags = list(dict.fromkeys([*danger_flags, *earlier_flags]))
        earlier_triage = None
        if answers.get("earlier_urgency"):
            earlier_triage = TriageResult(
                urgency_level=answers["earlier_urgency"],
                requires_vet=bool(answers.get("earlier_requires_vet")),
                danger_flags=earlier_flags,
                summary_text=answers.get("earlier_summary") or "",
                recommendation_text=answers.get("earlier_recommendation") or "",
            )

        result = record_sickness_report(
            session=session,
            user=user,
            animal=animal,
            symptoms=symptoms,
            danger_flags=combined_flags,
            symptom_duration_days=ONSET_TO_DURATION_DAYS.get(onset) if onset else None,
            trend=PROGRESSION_TO_TREND.get(progression) if progression else None,
            earlier_triage=earlier_triage,
        )
        animal_name = result.animal_name or "your animal"

        self._schedule_follow_up(
            session=session,
            user=user,
            animal_id=animal.id,
            observation_id=result.observation.id,
            animal_name=animal_name,
            symptoms=symptoms,
            urgency_level=result.triage.urgency_level,
        )

        _SICKNESS_FLOW.record_step(
            session=session,
            user=user,
            step=STEP_DONE,
            data={
                "problem_description": symptoms,
                "urgency_level": result.triage.urgency_level,
                "observation_id": str(result.observation.id),
            },
            close_as="completed",
        )

        if is_emergency_exit:
            return (
                f"This looked urgent, so I've recorded it right away for {animal_name} "
                f"without the usual follow-up questions.\n\n{result.triage.recommendation_text}"
            )

        summary = self._summarize_answers(animal_name, answers)
        return f"{summary}\n\n{result.triage.recommendation_text}"

    @staticmethod
    def _schedule_follow_up(
        *,
        session: Session,
        user: WhatsAppUser,
        animal_id: uuid.UUID,
        observation_id: uuid.UUID,
        animal_name: str,
        symptoms: str,
        urgency_level: str,
    ) -> None:
        from app.models.health_observation_follow_up import HealthObservationFollowUp

        excerpt = symptoms if len(symptoms) <= 80 else f"{symptoms[:77]}..."
        minutes = 10 if urgency_level in ("Emergency", "Urgent") else 10

        follow_up = HealthObservationFollowUp(
            health_observation_id=observation_id,
            livestock_id=animal_id,
            whatsapp_user_id=user.id,
            description=f"{animal_name} — {excerpt}",
            due_at=datetime.now(timezone.utc) + timedelta(minutes=minutes),
        )
        session.add(follow_up)
        session.commit()

    @staticmethod
    def _send_text(*, phone: str, text: str) -> bool:
        response = send_whatsapp_message(phone=phone, text=text)
        return response.status_code == 200

    _SUMMARY_LABELS: dict[str, str] = {
        "onset_time": "Onset",
        "progression": "Progression",
        "previous_history": "Had this before",
        "other_affected": "Other animals affected",
        "recent_changes": "Recent changes",
    }

    def _summarize_answers(self, animal_name: str, answers: dict) -> str:
        lines = [
            f"Here's what we've recorded for {animal_name}:",
            "",
            f"Problem: {answers.get('problem_description') or 'No description given.'}",
        ]

        for question_id, label in self._SUMMARY_LABELS.items():
            if question_id not in answers:
                continue
            question = get_question(question_id)
            if question is None:
                continue
            value = answers[question_id]
            if question.multi_select:
                titles = (
                    [self._option_title(question, v) for v in value] if value else []
                )
                display = ", ".join(titles) if titles else "None reported"
            else:
                display = self._option_title(question, value)
            lines.append(f"{label}: {display}")

        return "\n".join(lines)

    @staticmethod
    def _option_title(question: Question, option_id: str) -> str:
        for option in question.options:
            if option.id == option_id:
                return option.title
        return option_id

    @staticmethod
    def _parse_row_id(row_id: str) -> tuple[str, str] | None:
        body = row_id[len(_ROW_PREFIX) :]
        if "::" not in body:
            return None
        question_id, option_id = body.split("::", 1)
        return question_id, option_id

    def _get_open_session(
        self, *, user: WhatsAppUser, session: Session
    ) -> TriageSession | None:
        return session.exec(
            select(TriageSession)
            .where(TriageSession.whatsapp_user_id == user.id)
            .where(col(TriageSession.is_completed).is_(False))
            .order_by(col(TriageSession.created_at).desc())
        ).first()

    def note_follow_up_text(
        self, *, user: WhatsAppUser, session: Session, text: str
    ) -> str | None:
        """Keep a later typed warning from being lost while the tap questions are open.

        If the new text is an emergency, the report is recorded straight away and
        the urgent reply is returned so the farmer is not left answering questions.
        """
        from app.assistant.state import get_active_state
        from app.services.triage import evaluate_triage, keep_higher_urgency

        cleaned = text.strip()
        if not cleaned:
            return None
        state = get_active_state(session=session, user=user)
        if (
            state is None
            or state.flow != _SICKNESS_FLOW.flow_id
            or state.step != STEP_QUESTIONS
        ):
            return None
        triage_session = self._get_open_session(user=user, session=session)
        if triage_session is None:
            return None

        incoming = evaluate_triage(symptoms=cleaned)
        answers = dict(triage_session.answers)
        earlier = self._earlier_triage_from_answers(answers)
        kept = keep_higher_urgency(incoming, earlier)
        if earlier is not None and not self._is_higher_urgency(kept, earlier):
            return None

        answers.update(self._earlier_warning_fields(kept))
        extra = answers.get("problem_description") or ""
        if cleaned not in extra:
            answers["problem_description"] = (
                f"{extra} {cleaned}".strip() if extra else cleaned
            )

        if kept.urgency_level == "Emergency":
            reply = self._finalize(
                user=user,
                session=session,
                livestock_id=triage_session.livestock_id,
                answers=answers,
                danger_flags=list(kept.danger_flags),
                is_emergency_exit=True,
            )
            self._discard_open_sessions(user=user, session=session)
            return reply

        triage_session.answers = answers
        session.add(triage_session)
        session.commit()
        return None

    def discard_open_sessions(self, *, user: WhatsAppUser, session: Session) -> None:
        self._discard_open_sessions(user=user, session=session)

    @staticmethod
    def _earlier_warning_fields(result: object) -> dict:
        from app.services.triage import TriageResult

        if not isinstance(result, TriageResult):
            return {}
        return {
            "earlier_urgency": result.urgency_level,
            "earlier_danger_flags": list(result.danger_flags),
            "earlier_summary": result.summary_text,
            "earlier_recommendation": result.recommendation_text,
            "earlier_requires_vet": result.requires_vet,
        }

    @staticmethod
    def _is_higher_urgency(candidate: object, baseline: object) -> bool:
        from app.services.triage import TriageResult

        if not isinstance(candidate, TriageResult) or not isinstance(
            baseline, TriageResult
        ):
            return False
        order = ("Routine", "Prompt Review", "Urgent", "Emergency")
        return order.index(candidate.urgency_level) > order.index(
            baseline.urgency_level
        )

    @staticmethod
    def _earlier_triage_from_answers(answers: dict) -> object:
        from app.services.triage import TriageResult

        if not answers.get("earlier_urgency"):
            return None
        return TriageResult(
            urgency_level=answers["earlier_urgency"],
            requires_vet=bool(answers.get("earlier_requires_vet")),
            danger_flags=list(answers.get("earlier_danger_flags") or []),
            summary_text=answers.get("earlier_summary") or "",
            recommendation_text=answers.get("earlier_recommendation") or "",
        )

    def _discard_open_sessions(self, *, user: WhatsAppUser, session: Session) -> None:
        """Delete any incomplete session before starting a new one — an
        abandoned questionnaire isn't a meaningful record, unlike a
        completed one, so it's discarded rather than kept around."""
        open_sessions = session.exec(
            select(TriageSession)
            .where(TriageSession.whatsapp_user_id == user.id)
            .where(col(TriageSession.is_completed).is_(False))
        ).all()
        for s in open_sessions:
            session.delete(s)
        if open_sessions:
            session.commit()
