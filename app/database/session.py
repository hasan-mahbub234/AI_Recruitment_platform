from sqlalchemy.ext.asyncio import (create_async_engine, AsyncSession, async_sessionmaker )
from app.core.config import settings

# Database engine
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG_MODE,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True
)

# Database session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False
)

