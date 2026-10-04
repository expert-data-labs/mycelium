from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from mycelium.db.session import get_session
from mycelium.settings import get_settings


def get_current_user_id() -> UUID:
    """Single-user v1: always the seeded owner. Real auth replaces this one function later."""
    return get_settings().default_user_id


SessionDep = Annotated[AsyncSession, Depends(get_session)]
OwnerDep = Annotated[UUID, Depends(get_current_user_id)]
