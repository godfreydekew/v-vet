import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlmodel import Session, col, func, select

from app.core.security import get_password_hash, verify_password
from app.models import (
    Farm,
    FarmBase,
    FarmUpdate,
    HealthObservation,
    Livestock,
    LivestockCreate,
    LivestockImage,
    LivestockImageCreate,
    LivestockImagePublic,
    LivestockPublic,
    LivestockUpdate,
    User,
    UserCreate,
    UserRegister,
    UserUpdate,
)
from app.models.admin import AdminFarmerRow
from app.models.whatsapp import (
    WhatsAppMessage,
    WhatsAppMessageCreate,
    WhatsAppUser,
    WhatsAppUserCreate,
)


def create_user(*, session: Session, user_create: UserCreate) -> User:
    db_obj = User.model_validate(
        user_create, update={"hashed_password": get_password_hash(user_create.password)}
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def create_user_for_new_whatsapp(
    *, session: Session, whatsapp_user: WhatsAppUser
) -> User:
    """Create a web User account for a WhatsApp farmer who completed onboarding."""
    existing = session.exec(
        select(User).where(col(User.phone_number) == whatsapp_user.phone)
    ).first()
    if existing:
        return existing

    db_obj = User(
        full_name=whatsapp_user.full_name,
        phone_number=whatsapp_user.phone,
        district=whatsapp_user.district,
        email=None,
        hashed_password=get_password_hash(whatsapp_user.phone),
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def get_web_user_for_whatsapp(
    *, session: Session, whatsapp_user: WhatsAppUser
) -> User | None:
    """Find the web User that belongs to a WhatsApp farmer, if one exists yet."""
    if whatsapp_user.linked_user_id is not None:
        linked_user = session.get(User, whatsapp_user.linked_user_id)
        if linked_user is not None:
            return linked_user
    return session.exec(
        select(User).where(col(User.phone_number) == whatsapp_user.phone)
    ).first()


def register_web_user_for_whatsapp(
    *, session: Session, whatsapp_user: WhatsAppUser, user_register: UserRegister
) -> User:
    """Give a WhatsApp farmer web login details.

    Farmers who finished WhatsApp onboarding already have a web User without an
    email, so that User is claimed. Otherwise a new User is created. Either way
    the WhatsApp user ends up linked to it.
    """
    hashed_password = get_password_hash(user_register.password)
    web_user = get_web_user_for_whatsapp(session=session, whatsapp_user=whatsapp_user)
    if web_user is None:
        web_user = User(
            phone_number=whatsapp_user.phone,
            district=whatsapp_user.district,
            hashed_password=hashed_password,
        )

    web_user.email = user_register.email
    web_user.hashed_password = hashed_password
    web_user.full_name = user_register.full_name or whatsapp_user.full_name
    if user_register.address:
        web_user.address = user_register.address
    session.add(web_user)
    session.commit()
    session.refresh(web_user)

    whatsapp_user.linked_user_id = web_user.id
    session.add(whatsapp_user)
    session.commit()
    return web_user


def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> Any:
    user_data = user_in.model_dump(exclude_unset=True)
    extra_data = {}
    if "password" in user_data:
        password = user_data["password"]
        hashed_password = get_password_hash(password)
        extra_data["hashed_password"] = hashed_password
    db_user.sqlmodel_update(user_data, update=extra_data)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user


def get_user_by_email(*, session: Session, email: str) -> User | None:
    statement = select(User).where(User.email == email)
    session_user = session.exec(statement).first()
    return session_user


# ---------------------------------------------------------------------------
# Farm
# ---------------------------------------------------------------------------


def create_farm(*, session: Session, farm_in: FarmBase, farmer_id: uuid.UUID) -> Farm:
    farm = Farm.model_validate(farm_in, update={"farmer_id": farmer_id})
    session.add(farm)
    session.commit()
    session.refresh(farm)
    return farm


def get_or_create_default_farm(*, session: Session, user_id: uuid.UUID) -> Farm:
    """Return the user's oldest farm, or create a default livestock farm if they have none."""
    farm = session.exec(
        select(Farm)
        .where(Farm.farmer_id == user_id)
        .order_by(col(Farm.created_at))
        .limit(1)
    ).first()
    if farm:
        return farm
    farm = Farm(name="My Farm", farm_type="livestock", farmer_id=user_id)
    session.add(farm)
    session.commit()
    session.refresh(farm)
    return farm


def update_farm(*, session: Session, db_farm: Farm, farm_in: FarmUpdate) -> Farm:
    farm_data = farm_in.model_dump(exclude_unset=True)
    db_farm.sqlmodel_update(farm_data)
    session.add(db_farm)
    session.commit()
    session.refresh(db_farm)
    return db_farm


# ---------------------------------------------------------------------------
# Livestock
# ---------------------------------------------------------------------------


def _next_tag_sequence(*, session: Session, user_id: uuid.UUID, year_code: str) -> int:
    farm_ids = session.exec(select(Farm.id).where(Farm.farmer_id == user_id)).all()
    if not farm_ids:
        return 1
    tags = session.exec(
        select(Livestock.tag_number).where(col(Livestock.farm_id).in_(farm_ids))
    ).all()

    highest_sequence = 0
    for tag in tags:
        if not tag:
            continue
        # DISTRICT_CODE-UUID_PREFIX-YY-SEQUENCE.
        parts = tag.split("-")
        if len(parts) != 4:
            continue
        tag_year_code = parts[2]
        tag_sequence = parts[3]
        if tag_year_code != year_code or not tag_sequence.isdigit():
            continue
        highest_sequence = max(highest_sequence, int(tag_sequence))
    return highest_sequence + 1


UNKNOWN_YEAR_CODE = "XX"


def generate_livestock_tag(
    *, session: Session, user_id: uuid.UUID, district: str, year: int | None
) -> str:
    """Generate a unique tag: DISTRICT_CODE-UUID_PREFIX-YY-SEQUENCE.

    YY is the year the animal was born, or XX when that isn't known. SEQUENCE counts
    the farmer's animals with the same YY, so each birth year (and XX) starts at 0001.
    """

    from app.data.districts import get_district_code

    district_code = get_district_code(district) or "UNK"
    sequence_number = _next_tag_sequence(
        session=session, user_id=user_id, year_code=tag_year_code(year)
    )
    return format_livestock_tag(
        district_code=district_code,
        user_id=user_id,
        year=year,
        sequence=sequence_number,
    )


def tag_year_code(year: int | None) -> str:
    """The YY part of a tag: the last two digits of the birth year, or XX if it isn't known."""
    if year is None:
        return UNKNOWN_YEAR_CODE
    return str(year)[-2:]


def format_livestock_tag(
    *, district_code: str, user_id: uuid.UUID, year: int | None, sequence: int
) -> str:
    """Build a tag from its parts: DISTRICT_CODE-UUID_PREFIX-YY-SEQUENCE."""
    farmer_prefix = str(user_id).replace("-", "")[:3].upper()
    return f"{district_code}-{farmer_prefix}-{tag_year_code(year)}-{str(sequence).zfill(4)}"


def create_livestock(
    *,
    session: Session,
    livestock_in: LivestockCreate,
    user_id: uuid.UUID | None = None,
    district: str | None = None,
) -> Livestock:
    tag = livestock_in.tag_number
    if not tag and user_id and district:
        birth_year = (
            livestock_in.date_of_birth.year if livestock_in.date_of_birth else None
        )
        tag = generate_livestock_tag(
            session=session, user_id=user_id, district=district, year=birth_year
        )
    livestock = Livestock.model_validate(livestock_in, update={"tag_number": tag})
    session.add(livestock)
    session.commit()
    session.refresh(livestock)
    return livestock


def update_livestock(
    *, session: Session, db_livestock: Livestock, livestock_in: LivestockUpdate
) -> Livestock:
    data = livestock_in.model_dump(exclude_unset=True)
    image_url = data.pop("image_url", None) if "image_url" in data else None
    image_url_is_set = "image_url" in livestock_in.model_fields_set
    db_livestock.sqlmodel_update(data)
    session.add(db_livestock)

    if image_url_is_set:
        _upsert_primary_livestock_image(
            session=session,
            livestock_id=db_livestock.id,
            image_url=image_url,
        )

    session.commit()
    session.refresh(db_livestock)
    return db_livestock


def list_livestock_images(
    *, session: Session, livestock_id: uuid.UUID
) -> list[LivestockImage]:
    return list(
        session.exec(
            select(LivestockImage)
            .where(LivestockImage.livestock_id == livestock_id)
            .order_by(
                col(LivestockImage.is_primary).desc(), col(LivestockImage.created_at)
            )
        ).all()
    )


def get_livestock_image_by_url(
    *, session: Session, livestock_id: uuid.UUID, image_url: str
) -> LivestockImage | None:
    return session.exec(
        select(LivestockImage).where(
            LivestockImage.livestock_id == livestock_id,
            LivestockImage.image_url == image_url,
        )
    ).first()


def create_livestock_image(
    *,
    session: Session,
    livestock_id: uuid.UUID,
    image_in: LivestockImageCreate,
) -> LivestockImage:
    if image_in.is_primary:
        images = session.exec(
            select(LivestockImage).where(LivestockImage.livestock_id == livestock_id)
        ).all()
        for img in images:
            img.is_primary = False
            session.add(img)

    image = LivestockImage.model_validate(
        image_in, update={"livestock_id": livestock_id}
    )
    session.add(image)
    session.commit()
    session.refresh(image)
    return image


def delete_livestock_image(
    *, session: Session, livestock_id: uuid.UUID, image_id: uuid.UUID
) -> bool:
    image = session.exec(
        select(LivestockImage).where(
            LivestockImage.id == image_id,
            LivestockImage.livestock_id == livestock_id,
        )
    ).first()
    if not image:
        return False
    session.delete(image)
    session.commit()
    return True


def serialize_livestock(*, session: Session, livestock: Livestock) -> LivestockPublic:
    images = list_livestock_images(session=session, livestock_id=livestock.id)
    image_public = [LivestockImagePublic.model_validate(img) for img in images]
    primary = next((img for img in images if img.is_primary), None)
    primary = primary or (images[0] if images else None)
    return LivestockPublic.model_validate(
        livestock,
        update={
            "image_url": primary.image_url if primary else None,
            "images": image_public,
        },
    )


def serialize_livestock_list(
    *, session: Session, livestock_items: list[Livestock]
) -> list[LivestockPublic]:
    if not livestock_items:
        return []
    ids = [item.id for item in livestock_items]
    images = session.exec(
        select(LivestockImage)
        .where(col(LivestockImage.livestock_id).in_(ids))
        .order_by(col(LivestockImage.is_primary).desc(), col(LivestockImage.created_at))
    ).all()

    by_livestock: dict[uuid.UUID, list[LivestockImage]] = {
        livestock_id: [] for livestock_id in ids
    }
    for img in images:
        by_livestock.setdefault(img.livestock_id, []).append(img)

    result: list[LivestockPublic] = []
    for item in livestock_items:
        item_images = by_livestock.get(item.id, [])
        image_public = [LivestockImagePublic.model_validate(img) for img in item_images]
        primary = next((img for img in item_images if img.is_primary), None)
        primary = primary or (item_images[0] if item_images else None)
        result.append(
            LivestockPublic.model_validate(
                item,
                update={
                    "image_url": primary.image_url if primary else None,
                    "images": image_public,
                },
            )
        )
    return result


def _upsert_primary_livestock_image(
    *, session: Session, livestock_id: uuid.UUID, image_url: str | None
) -> None:
    images = session.exec(
        select(LivestockImage)
        .where(LivestockImage.livestock_id == livestock_id)
        .order_by(col(LivestockImage.is_primary).desc(), col(LivestockImage.created_at))
    ).all()
    primary = next((img for img in images if img.is_primary), None)
    primary = primary or (images[0] if images else None)

    if image_url is None:
        if primary:
            session.delete(primary)
        return

    if primary:
        primary.image_url = image_url
        session.add(primary)
        return

    session.add(
        LivestockImage.model_validate(
            LivestockImageCreate(
                image_url=image_url, ai_analysis=None, is_primary=True
            ),
            update={"livestock_id": livestock_id},
        )
    )


# ---------------------------------------------------------------------------
DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"


def authenticate(*, session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        # Prevent timing attacks by running password verification even when user doesn't exist
        # This ensures the response time is similar whether or not the email exists
        verify_password(password, DUMMY_HASH)
        return None
    verified, updated_password_hash = verify_password(password, db_user.hashed_password)
    if not verified:
        return None
    if updated_password_hash:
        db_user.hashed_password = updated_password_hash
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
    return db_user


def get_all_active_users(*, session: Session) -> list[User]:
    """Get all active users in the system."""
    statement = select(User).where(User.is_active)
    return list(session.exec(statement).all())


# ---------------------------------------------------------------------------
# WhatsApp
# ---------------------------------------------------------------------------


def get_whatsapp_user_by_phone(*, session: Session, phone: str) -> WhatsAppUser | None:
    return session.exec(select(WhatsAppUser).where(WhatsAppUser.phone == phone)).first()


def create_whatsapp_user(
    *, session: Session, user_in: WhatsAppUserCreate
) -> WhatsAppUser:
    """
    Register a new WhatsApp farmer.
    """
    user = WhatsAppUser.model_validate(
        user_in,
        update={"hashed_password": get_password_hash(user_in.phone)},
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def complete_onboarding(*, session: Session, user: WhatsAppUser) -> WhatsAppUser:
    """Mark the WhatsApp user as fully onboarded."""
    new_user = create_user_for_new_whatsapp(session=session, whatsapp_user=user)
    user.linked_user_id = new_user.id
    user.is_fully_onboarded = True
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def save_whatsapp_message(
    *, session: Session, user: WhatsAppUser, msg_in: WhatsAppMessageCreate
) -> WhatsAppMessage:
    """Persist a single inbound or outbound WhatsApp message."""
    message = WhatsAppMessage.model_validate(msg_in, update={"user_id": user.id})
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def get_conversation_history(
    *, session: Session, phone: str, limit: int = 10
) -> list[WhatsAppMessage]:
    """
    Return the last `limit` messages for a phone number in chronological order
    (oldest first), ready to be fed as context to the AI.
    """
    rows = session.exec(
        select(WhatsAppMessage)
        .where(WhatsAppMessage.phone == phone)
        .order_by(col(WhatsAppMessage.created_at).desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def get_livestock_for_user(
    *,
    session: Session,
    user_id: uuid.UUID,
    limit: int | None = 10,
    gender: str | None = None,
) -> list[Livestock]:
    """Return active livestock across all farms owned by user_id, capped at `limit` (None = no cap).
    gender, if given, restricts to that gender (e.g. record_birth's dam selection: females only).

    The list is always in the same order: oldest first, then by id. WhatsApp animal
    lists are paged from this result, so an unstable order can skip or repeat an animal
    when a record is updated between pages.
    """
    farm_ids = session.exec(select(Farm.id).where(Farm.farmer_id == user_id)).all()
    if not farm_ids:
        return []
    query = (
        select(Livestock)
        .where(col(Livestock.farm_id).in_(farm_ids))
        .where(Livestock.lifecycle_status == "active")
        .order_by(col(Livestock.created_at), col(Livestock.id))
    )
    if gender is not None:
        query = query.where(Livestock.gender == gender)
    if limit is not None:
        query = query.limit(limit)
    rows = session.exec(query).all()
    return list(rows)


def get_livestock_by_id_for_user(
    *, session: Session, user_id: uuid.UUID, livestock_id: uuid.UUID
) -> Livestock | None:
    """Fetch a single livestock record, scoped to farms owned by user_id."""
    farm_ids = session.exec(select(Farm.id).where(Farm.farmer_id == user_id)).all()
    if not farm_ids:
        return None
    return session.exec(
        select(Livestock)
        .where(Livestock.id == livestock_id)
        .where(col(Livestock.farm_id).in_(farm_ids))
    ).first()


def get_latest_observations_for_user(
    *, session: Session, user_id: uuid.UUID
) -> dict[uuid.UUID, HealthObservation]:
    """
    Most recent HealthObservation per animal, across all farms owned by
    user_id —
    """
    farm_ids = session.exec(select(Farm.id).where(Farm.farmer_id == user_id)).all()
    if not farm_ids:
        return {}
    livestock_ids = session.exec(
        select(Livestock.id).where(col(Livestock.farm_id).in_(farm_ids))
    ).all()
    if not livestock_ids:
        return {}
    rows = session.exec(
        select(HealthObservation)
        .where(col(HealthObservation.livestock_id).in_(livestock_ids))
        .order_by(col(HealthObservation.observed_at).desc())
    ).all()
    latest: dict[uuid.UUID, HealthObservation] = {}
    for obs in rows:
        if obs.livestock_id not in latest:
            latest[obs.livestock_id] = obs
    return latest


def get_observations_for_livestock(
    *, session: Session, livestock_id: uuid.UUID, limit: int = 5
) -> list[HealthObservation]:
    """Most recent observations for one animal, newest first."""
    rows = session.exec(
        select(HealthObservation)
        .where(HealthObservation.livestock_id == livestock_id)
        .order_by(col(HealthObservation.observed_at).desc())
        .limit(limit)
    ).all()
    return list(rows)


def get_livestock_by_name_for_user(
    *, session: Session, user_id: uuid.UUID, name: str
) -> list[Livestock]:
    """Case-insensitive name search across all farms owned by user_id."""
    farm_ids = session.exec(select(Farm.id).where(Farm.farmer_id == user_id)).all()
    if not farm_ids:
        return []
    rows = session.exec(
        select(Livestock)
        .where(col(Livestock.farm_id).in_(farm_ids))
        .where(col(Livestock.name).ilike(f"%{name}%"))
    ).all()
    return list(rows)


def create_livestock_from_whatsapp(
    *,
    session: Session,
    user_id: uuid.UUID,
    district: str,
    name: str | None = None,
    gender: str | None = None,
    breed: str | None = None,
    weight_kg: float | None = None,
    date_of_birth: date | None = None,
) -> Livestock:
    """Get or create the user's default farm, then create the livestock record with an auto-generated tag."""
    farm = get_or_create_default_farm(session=session, user_id=user_id)
    birth_year = date_of_birth.year if date_of_birth else None
    tag = generate_livestock_tag(
        session=session, user_id=user_id, district=district, year=birth_year
    )
    animal = Livestock(
        farm_id=farm.id,
        name=name,
        tag_number=tag,
        gender=gender,
        breed=breed,
        weight_kg=weight_kg,
        date_of_birth=date_of_birth,
    )
    session.add(animal)
    session.commit()
    session.refresh(animal)
    return animal


# ---------------------------------------------------------------------------
# Admin — farmer overview
# ---------------------------------------------------------------------------


def get_admin_farmer_rows(*, session: Session) -> list[AdminFarmerRow]:
    """Build one summary row per farmer for the admin pages.

    A farmer can exist as a web User, a WhatsAppUser, or both (linked via
    WhatsAppUser.linked_user_id). Farmers still in WhatsApp onboarding only
    have a WhatsAppUser, so both tables are read and merged here.
    """
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)

    farmer_users = session.exec(select(User).where(col(User.role) == "farmer")).all()
    whatsapp_users = session.exec(select(WhatsAppUser)).all()

    # Messages sent by each farmer, keyed by WhatsAppUser.id
    message_stats_rows = session.exec(
        select(
            WhatsAppMessage.user_id,
            func.count(col(WhatsAppMessage.id)),
            func.count(col(WhatsAppMessage.id)).filter(
                col(WhatsAppMessage.created_at) >= seven_days_ago
            ),
            func.max(col(WhatsAppMessage.created_at)),
        )
        .where(col(WhatsAppMessage.role) == "farmer")
        .group_by(col(WhatsAppMessage.user_id))
    ).all()
    message_stats_by_whatsapp_id = {}
    for whatsapp_user_id, total, last_7_days, last_message_at in message_stats_rows:
        message_stats_by_whatsapp_id[whatsapp_user_id] = {
            "message_count": total,
            "messages_last_7_days": last_7_days,
            "last_message_at": last_message_at,
        }

    # Farms per farmer, keyed by User.id
    farm_count_rows = session.exec(
        select(Farm.farmer_id, func.count(col(Farm.id))).group_by(col(Farm.farmer_id))
    ).all()
    farm_count_by_user_id = {}
    for farmer_id, farm_count in farm_count_rows:
        farm_count_by_user_id[farmer_id] = farm_count

    # Animals still on the farm, per farmer, keyed by User.id
    animal_stats_rows = session.exec(
        select(
            Farm.farmer_id,
            func.count(col(Livestock.id)),
            func.count(col(Livestock.id)).filter(
                col(Livestock.health_status).in_(["sick", "recovering"])
            ),
        )
        .join(Farm, col(Livestock.farm_id) == col(Farm.id))
        .where(col(Livestock.lifecycle_status) == "active")
        .group_by(col(Farm.farmer_id))
    ).all()
    animal_stats_by_user_id = {}
    for farmer_id, animal_count, sick_count in animal_stats_rows:
        animal_stats_by_user_id[farmer_id] = {
            "animal_count": animal_count,
            "sick_count": sick_count,
        }

    # Pair each WhatsApp user with their web User through linked_user_id.
    farmer_user_ids = {user.id for user in farmer_users}
    whatsapp_user_by_web_user_id = {}
    unlinked_whatsapp_users = []
    for whatsapp_user in whatsapp_users:
        if whatsapp_user.linked_user_id in farmer_user_ids:
            whatsapp_user_by_web_user_id[whatsapp_user.linked_user_id] = whatsapp_user
        else:
            unlinked_whatsapp_users.append(whatsapp_user)

    rows: list[AdminFarmerRow] = []

    for user in farmer_users:
        whatsapp_user = whatsapp_user_by_web_user_id.get(user.id)
        message_stats = {}
        if whatsapp_user is not None:
            message_stats = message_stats_by_whatsapp_id.get(whatsapp_user.id, {})
        animal_stats = animal_stats_by_user_id.get(user.id, {})

        # Farmers who came in through WhatsApp registered when they first messaged.
        registered_at = user.created_at
        if whatsapp_user is not None:
            registered_at = whatsapp_user.created_at

        rows.append(
            AdminFarmerRow(
                user_id=user.id,
                whatsapp_user_id=whatsapp_user.id if whatsapp_user else None,
                full_name=user.full_name
                or (whatsapp_user.full_name if whatsapp_user else None),
                phone_number=user.phone_number,
                email=user.email,
                district=user.district
                or (whatsapp_user.district if whatsapp_user else None),
                address=user.address,
                preferred_language=whatsapp_user.preferred_language
                if whatsapp_user
                else None,
                status="active",
                has_web_account=user.email is not None,
                registered_at=registered_at,
                farm_count=farm_count_by_user_id.get(user.id, 0),
                **message_stats,
                **animal_stats,
            )
        )

    for whatsapp_user in unlinked_whatsapp_users:
        message_stats = message_stats_by_whatsapp_id.get(whatsapp_user.id, {})
        rows.append(
            AdminFarmerRow(
                whatsapp_user_id=whatsapp_user.id,
                full_name=whatsapp_user.full_name,
                phone_number=whatsapp_user.phone,
                district=whatsapp_user.district,
                preferred_language=whatsapp_user.preferred_language,
                status="active" if whatsapp_user.is_fully_onboarded else "onboarding",
                has_web_account=False,
                registered_at=whatsapp_user.created_at,
                **message_stats,
            )
        )

    # Newest registrations first; farmers with no date go last.
    oldest_possible = datetime.min.replace(tzinfo=timezone.utc)
    rows.sort(key=lambda row: row.registered_at or oldest_possible, reverse=True)
    return rows
