import uuid
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel

DeletionRequestStatus = Literal["pending", "cancelled"]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DataDeletionRequest(SQLModel, table=True):
    """A farmer asked V-Vet to delete their records. Saving this does not delete anything."""

    __tablename__ = "data_deletion_request"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    whatsapp_user_id: uuid.UUID = Field(
        foreign_key="whatsapp_user.id", index=True, ondelete="CASCADE"
    )
    phone: str = Field(max_length=20, index=True)
    status: str = Field(default="pending", max_length=20)
    requested_at: datetime = Field(
        default_factory=_utcnow,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class DataDeletionRequestPublic(SQLModel):
    id: uuid.UUID
    whatsapp_user_id: uuid.UUID
    phone: str
    status: DeletionRequestStatus
    requested_at: datetime
    full_name: str | None = None


class DataDeletionRequestsPublic(SQLModel):
    data: list[DataDeletionRequestPublic]
    count: int
