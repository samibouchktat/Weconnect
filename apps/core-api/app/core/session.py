from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


async def database_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(
        request.app.state.resources.database, expire_on_commit=False
    ) as session:
        yield session


DatabaseSession = Annotated[AsyncSession, Depends(database_session)]
