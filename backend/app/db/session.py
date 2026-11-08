from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(
    settings.effective_app_database_url, pool_pre_ping=True, hide_parameters=True
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
