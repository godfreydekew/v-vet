# Re-export all models so that existing imports (e.g. `from app.models import User`)
# continue to work after the migration from models.py to the models/ package.
#
# Importing all table models here also ensures SQLModel registers every table
# before Alembic or SQLModel.metadata.create_all() is called.

from sqlmodel import SQLModel

from app.models.conversation_state import ConversationState
from app.models.data_deletion_request import (
    DataDeletionRequest,
    DataDeletionRequestPublic,
    DataDeletionRequestsPublic,
)
from app.models.farm import (
    Farm,
    FarmBase,
    FarmCreate,
    FarmPublic,
    FarmsPublic,
    FarmUpdate,
)
from app.models.health_observation import (
    HealthObservation,
    HealthObservationBase,
    HealthObservationCreate,
    HealthObservationPublic,
    HealthObservationsPublic,
    HealthObservationUpdate,
)
from app.models.health_observation_follow_up import HealthObservationFollowUp
from app.models.livestock import (
    Livestock,
    LivestockBase,
    LivestockCreate,
    LivestockPublic,
    LivestocksPublic,
    LivestockUpdate,
)
from app.models.livestock_image import (
    LivestockImage,
    LivestockImageAnalyzeRequest,
    LivestockImageBase,
    LivestockImageCreate,
    LivestockImagePublic,
    LivestockImagesPublic,
    LivestockImageUpdate,
)
from app.models.livestock_parentage import LivestockParentage
from app.models.shared import (
    BroadcastEmailRequest,
    Message,
    NewPassword,
    Token,
    TokenPayload,
)
from app.models.treatment import (
    Treatment,
    TreatmentBase,
    TreatmentCreate,
    TreatmentPublic,
    TreatmentsPublic,
    TreatmentUpdate,
)
from app.models.triage_session import TriageSession
from app.models.user import (
    UpdatePassword,
    User,
    UserBase,
    UserCreate,
    UserPublic,
    UserRegister,
    UsersPublic,
    UserUpdate,
    UserUpdateMe,
)
from app.models.vaccination import (
    Vaccination,
    VaccinationBase,
    VaccinationCreate,
    VaccinationPublic,
    VaccinationsPublic,
    VaccinationUpdate,
)
from app.models.vet_profile import (
    VetProfile,
    VetProfileBase,
    VetProfileCreate,
    VetProfilePublic,
    VetProfileUpdate,
)
from app.models.vet_request import (
    VetRequest,
    VetRequestBase,
    VetRequestCreate,
    VetRequestPublic,
    VetRequestsPublic,
    VetRequestSubmit,
    VetRequestUpdate,
)
from app.models.vet_response import (
    VetResponse,
    VetResponseBase,
    VetResponseCreate,
    VetResponsePublic,
    VetResponseUpdate,
)
from app.models.whatsapp import (
    IncomingMessage,
    WhatsAppMessage,
    WhatsAppMessageCreate,
    WhatsAppMessagePublic,
    WhatsAppMessagesPublic,
    WhatsAppUser,
    WhatsAppUserCreate,
    WhatsAppUserPublic,
    WhatsAppUserUpdate,
)

__all__ = [
    # SQLModel
    "SQLModel",
    # Shared
    "BroadcastEmailRequest",
    "Message",
    "NewPassword",
    "Token",
    "TokenPayload",
    # User
    "UpdatePassword",
    "User",
    "UserBase",
    "UserCreate",
    "UserPublic",
    "UserRegister",
    "UsersPublic",
    "UserUpdate",
    "UserUpdateMe",
    # Farm
    "Farm",
    "FarmBase",
    "FarmCreate",
    "FarmPublic",
    "FarmsPublic",
    "FarmUpdate",
    # Livestock
    "Livestock",
    "LivestockBase",
    "LivestockCreate",
    "LivestockPublic",
    "LivestocksPublic",
    "LivestockUpdate",
    "LivestockImage",
    "LivestockImageBase",
    "LivestockImageCreate",
    "LivestockImageAnalyzeRequest",
    "LivestockImagePublic",
    "LivestockImagesPublic",
    "LivestockImageUpdate",
    "LivestockParentage",
    # HealthObservation
    "HealthObservation",
    "HealthObservationBase",
    "HealthObservationCreate",
    "HealthObservationPublic",
    "HealthObservationsPublic",
    "HealthObservationUpdate",
    "HealthObservationFollowUp",
    # TriageSession
    "TriageSession",
    # ConversationState
    "ConversationState",
    # DataDeletionRequest
    "DataDeletionRequest",
    "DataDeletionRequestPublic",
    "DataDeletionRequestsPublic",
    # Vaccination
    "Vaccination",
    "VaccinationBase",
    "VaccinationCreate",
    "VaccinationPublic",
    "VaccinationsPublic",
    "VaccinationUpdate",
    # Treatment
    "Treatment",
    "TreatmentBase",
    "TreatmentCreate",
    "TreatmentPublic",
    "TreatmentsPublic",
    "TreatmentUpdate",
    # VetProfile
    "VetProfile",
    "VetProfileBase",
    "VetProfileCreate",
    "VetProfilePublic",
    "VetProfileUpdate",
    # VetRequest
    "VetRequest",
    "VetRequestBase",
    "VetRequestCreate",
    "VetRequestPublic",
    "VetRequestsPublic",
    "VetRequestSubmit",
    "VetRequestUpdate",
    # VetResponse
    "VetResponse",
    "VetResponseBase",
    "VetResponseCreate",
    "VetResponsePublic",
    "VetResponseUpdate",
    # WhatsApp
    "IncomingMessage",
    "WhatsAppUser",
    "WhatsAppUserCreate",
    "WhatsAppUserPublic",
    "WhatsAppUserUpdate",
    "WhatsAppMessage",
    "WhatsAppMessageCreate",
    "WhatsAppMessagePublic",
    "WhatsAppMessagesPublic",
]
