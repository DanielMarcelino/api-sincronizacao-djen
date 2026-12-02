from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from core.database import Session


async def get_db_session() -> AsyncGenerator:
    """
    Fornece uma sessão assíncrona do banco de dados.
    Garante o fechamento da sessão após a utilização.
    """
    session: AsyncSession = Session()
    try:
        yield session
    finally:
        await session.close()
