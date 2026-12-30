from typing import Any

from fastapi import APIRouter, Depends

from app import crud
from app.api.deps import SessionDep, get_current_active_superuser
from app.models.admin import AdminFarmersPublic
from app.models.data_deletion_request import (
    DataDeletionRequestPublic,
    DataDeletionRequestsPublic,
)
from app.models.whatsapp import WhatsAppUser
from app.services.deletion_requests import list_pending_deletion_requests

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(get_current_active_superuser)],
)


@router.get("/farmers", response_model=AdminFarmersPublic)
def list_admin_farmers(session: SessionDep) -> Any:
    """Every farmer (web and WhatsApp) with registration, message, farm and animal stats."""
    rows = crud.get_admin_farmer_rows(session=session)
    return AdminFarmersPublic(data=rows, count=len(rows))


@router.get("/deletion-requests", response_model=DataDeletionRequestsPublic)
def list_admin_deletion_requests(session: SessionDep) -> Any:
    """Pending WhatsApp requests to delete a farmer's records. Nothing is deleted here."""
    requests = list_pending_deletion_requests(session=session)
    data = []
    for request in requests:
        user = session.get(WhatsAppUser, request.whatsapp_user_id)
        data.append(
            DataDeletionRequestPublic(
                id=request.id,
                whatsapp_user_id=request.whatsapp_user_id,
                phone=request.phone,
                status=request.status,  # type: ignore[arg-type]
                requested_at=request.requested_at,
                full_name=user.full_name if user is not None else None,
            )
        )
    return DataDeletionRequestsPublic(data=data, count=len(data))
