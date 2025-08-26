from typing import AsyncIterator
from urllib.parse import urlparse

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from config import settings

engine = create_async_engine(
    str(settings.DATABASE_URL),
    pool_pre_ping=True,
    pool_recycle=3600,
    pool_size=10,
    max_overflow=20,
)

async_session = async_sessionmaker(engine, expire_on_commit=False)


async def db_session() -> AsyncIterator[AsyncSession]:
    """
    Database Session Generator.

    :return: A database session.
    """
    async with async_session() as session:  # type: AsyncSession
        async with session.begin():
            try:
                yield session
            except Exception:
                await session.rollback()
                raise


class Base(DeclarativeBase):
    """
    Base class for defining database tables.
    """

    pass


parsed_url = urlparse(settings.REDIS_URL)
username = parsed_url.username
password = parsed_url.password
host = parsed_url.hostname
port = parsed_url.port

if settings.is_production:
    redis = Redis(
        host=host,
        port=port,
        username=username,
        password=password,
        ssl=False,
        decode_responses=True,
    )
    redis_pubsub = redis.pubsub()

if settings.is_development:
    redis = Redis(
        host=host, port=port, decode_responses=True, ssl=True, ssl_cert_reqs=None
    )
    redis_pubsub = redis.pubsub()

if settings.is_local:
    redis = Redis(
        host=host, port=port, decode_responses=True, ssl=False, ssl_cert_reqs=None
    )
    redis_pubsub = redis.pubsub()
