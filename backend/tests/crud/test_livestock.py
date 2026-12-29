"""Livestock list order, against the throwaway test database.

Each test runs inside a transaction that is rolled back afterwards.
"""

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import Session

from app.core.db import engine
from app.crud import (
    get_livestock_for_user,
    get_or_create_default_farm,
    update_livestock,
)
from app.models import Livestock, LivestockUpdate, User

PAGE_SIZE = 9
HERD_SIZE = 21


@pytest.fixture
def session() -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    db_session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield db_session
    db_session.close()
    transaction.rollback()
    connection.close()


def _farmer_with_herd(session: Session, *, count: int) -> tuple[User, list[Livestock]]:
    farmer = User(
        email=None, hashed_password="x", full_name="Tendai", district="Harare"
    )
    session.add(farmer)
    session.commit()
    farm = get_or_create_default_farm(session=session, user_id=farmer.id)
    animals: list[Livestock] = []
    started_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(count):
        animal = Livestock(
            farm_id=farm.id,
            name=f"Cow {index:02d}",
            tag_number=f"HAR-ABC-24-{index:04d}",
            gender="female" if index % 2 == 0 else "male",
            # Insert newest first so the list cannot rely on insertion order.
            created_at=started_at + timedelta(days=count - index),
        )
        session.add(animal)
        animals.append(animal)
    session.commit()
    for animal in animals:
        session.refresh(animal)
    return farmer, animals


def _ids(animals: list[Livestock]) -> list[uuid.UUID]:
    return [animal.id for animal in animals]


def test_livestock_list_is_ordered_by_created_at_then_id(session: Session) -> None:
    farmer, animals = _farmer_with_herd(session, count=HERD_SIZE)

    listed = get_livestock_for_user(session=session, user_id=farmer.id, limit=None)

    expected = sorted(animals, key=lambda animal: (animal.created_at, animal.id))
    assert _ids(listed) == _ids(expected)


def test_livestock_list_keeps_the_same_order_after_an_update(session: Session) -> None:
    farmer, animals = _farmer_with_herd(session, count=HERD_SIZE)

    first = get_livestock_for_user(session=session, user_id=farmer.id, limit=None)
    updated = update_livestock(
        session=session,
        db_livestock=animals[10],
        livestock_in=LivestockUpdate(health_status="sick"),
    )
    second = get_livestock_for_user(session=session, user_id=farmer.id, limit=None)

    assert updated.health_status == "sick"
    assert _ids(first) == _ids(second)


def test_paged_herd_does_not_skip_or_repeat_after_an_update(session: Session) -> None:
    farmer, animals = _farmer_with_herd(session, count=HERD_SIZE)

    herd = get_livestock_for_user(session=session, user_id=farmer.id, limit=None)
    page_one = herd[0:PAGE_SIZE]
    update_livestock(
        session=session,
        db_livestock=animals[0],
        livestock_in=LivestockUpdate(health_status="sick", notes="checked"),
    )
    herd_after_update = get_livestock_for_user(
        session=session, user_id=farmer.id, limit=None
    )
    page_two = herd_after_update[PAGE_SIZE : PAGE_SIZE * 2]
    page_three = herd_after_update[PAGE_SIZE * 2 :]

    paged_ids = _ids(page_one) + _ids(page_two) + _ids(page_three)
    assert len(paged_ids) == HERD_SIZE
    assert len(set(paged_ids)) == HERD_SIZE
    assert set(paged_ids) == {animal.id for animal in animals}
