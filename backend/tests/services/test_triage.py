from app.services.triage import evaluate_triage, keep_higher_urgency


def test_triage_emergency_cannot_stand():
    result = evaluate_triage(
        symptoms="Cow is lying down and cannot get up",
        danger_flags=["cannot_stand"],
    )
    assert result.urgency_level == "Emergency"
    assert result.requires_vet is True
    assert "cannot_stand" in result.danger_flags
    assert "CRITICAL ALERT" in result.recommendation_text
    assert "emergency" in result.recommendation_text.lower()


def test_triage_urgent_worsening_not_eating():
    result = evaluate_triage(
        symptoms="Not eating and seems weak",
        trend="worsening",
        symptom_duration_days=2,
    )
    assert result.urgency_level == "Urgent"
    assert result.requires_vet is True
    assert "URGENT CARE RECOMMENDED" in result.recommendation_text


def test_triage_routine():
    result = evaluate_triage(
        symptoms="Looks normal, just checking up",
        trend="stable",
    )
    assert result.urgency_level == "Routine"
    assert result.requires_vet is False
    assert "ROUTINE CARE" in result.recommendation_text


def test_later_result_cannot_drop_below_an_earlier_emergency() -> None:
    earlier = evaluate_triage(symptoms="cannot stand and struggling to breathe")
    later = evaluate_triage(symptoms="Looks normal, just checking up", trend="stable")

    kept = keep_higher_urgency(later, earlier)

    assert earlier.urgency_level == "Emergency"
    assert later.urgency_level == "Routine"
    assert kept.urgency_level == "Emergency"
    assert "CRITICAL ALERT" in kept.recommendation_text
