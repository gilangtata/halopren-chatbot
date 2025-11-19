"""
Database connection and session management.

Provides SQLAlchemy async engine with connection pooling and session management.
"""

from typing import AsyncGenerator

from sqlalchemy import create_engine, event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import Pool

from app.core.config import settings

# Create declarative base for ORM models
Base = declarative_base()

# Synchronous engine (for migrations and admin tasks)
sync_engine = create_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping,
    echo=settings.db_echo,
)

# Synchronous session factory
SyncSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=sync_engine,
)

# Async engine (for FastAPI endpoints)
async_engine = create_async_engine(
    settings.async_database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=settings.db_pool_pre_ping,
    echo=settings.db_echo,
)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


@event.listens_for(Pool, "connect")
def set_postgres_pragma(dbapi_connection, connection_record):
    """
    Set PostgreSQL connection parameters on connect.

    Enables pgvector extension and sets optimal parameters.
    """
    cursor = dbapi_connection.cursor()
    # Enable pgvector extension if not already enabled
    try:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
        dbapi_connection.commit()
    except Exception:
        # Extension might already exist or user lacks permissions
        dbapi_connection.rollback()
    finally:
        cursor.close()


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency for getting async database session.

    Yields:
        AsyncSession: Database session

    Example:
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_async_session)):
            result = await db.execute(select(Item))
            return result.scalars().all()
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


def get_sync_session() -> Session:
    """
    Get synchronous database session.

    Yields:
        Session: Synchronous database session

    Example:
        with get_sync_session() as session:
            result = session.execute(select(Item))
            items = result.scalars().all()
    """
    session = SyncSessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


async def init_db() -> None:
    """
    Initialize database.

    Creates all tables defined in Base metadata.
    Should be called on application startup.
    """
    async with async_engine.begin() as conn:
        # Create pgvector extension
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        # Create all tables
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """
    Close database connections.

    Disposes of the async engine and closes all connections.
    Should be called on application shutdown.
    """
    await async_engine.dispose()


async def check_db_connection() -> bool:
    """
    Check database connection health.

    Performs a simple SELECT 1 query to verify database connectivity.
    Uses a separate session with timeout to avoid blocking health checks.

    Returns:
        bool: True if connection is healthy, False otherwise
    """
    import logging
    from asyncio import wait_for, TimeoutError as AsyncTimeoutError

    logger = logging.getLogger(__name__)

    try:
        # Use timeout to prevent hanging health checks (5 seconds)
        async def _check():
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))

        await wait_for(_check(), timeout=5.0)
        return True
    except AsyncTimeoutError:
        logger.error(
            "Database connection check failed: Timeout after 5 seconds",
            extra={
                "error_type": "timeout",
                "database_url": settings.async_database_url.split("@")[-1],  # Log without credentials
            },
        )
        return False
    except Exception as e:
        logger.error(
            f"Database connection check failed: {type(e).__name__}: {e}",
            extra={
                "error_type": type(e).__name__,
                "error_message": str(e),
                "database_url": settings.async_database_url.split("@")[-1],  # Log without credentials
            },
            exc_info=True,
        )
        return False


# Export commonly used items
__all__ = [
    "Base",
    "sync_engine",
    "async_engine",
    "AsyncSessionLocal",
    "SyncSessionLocal",
    "get_async_session",
    "get_sync_session",
    "init_db",
    "close_db",
    "check_db_connection",
]
