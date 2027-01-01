"""Admins can see pending WhatsApp deletion requests."""

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models.data_deletion_request import DataDeletionRequest
from app.models.whatsapp import WhatsAppUser


def test_admin_can_list_pending_deletion_requests(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    user = WhatsAppUser(
        phone="263779990001",
        hashed_password="x",
        is_fully_onboarded=True,
        full_name="Rudo Ncube",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    request = DataDeletionRequest(
        whatsapp_user_id=user.id, phone=user.phone, status="pending"
    )
    db.add(request)
    db.commit()

    response = client.get(
        f"{settings.API_V1_STR}/admin/deletion-requests",
        headers=superuser_token_headers,
    )

    assert response.status_code == 200
    body = response.json()
    phones = [item["phone"] for item in body["data"]]
    assert "263779990001" in phones
    match = next(item for item in body["data"] if item["phone"] == "263779990001")
    assert match["full_name"] == "Rudo Ncube"
    assert match["status"] == "pending"


def test_farmer_cannot_list_deletion_requests(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/admin/deletion-requests",
        headers=normal_user_token_headers,
    )

    assert response.status_code == 403
