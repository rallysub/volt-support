import asyncio
import logging

from alembic import context
from sqlalchemy.engine import Connection

from app.config import DatabaseSettings
from app.database import create_engine
from app.models import Base

logging.basicConfig(level=logging.INFO)
config = context.config
database_url = config.attributes.get("database_url") or DatabaseSettings().database_url


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_engine(database_url)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(url=database_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_migrations_online())
