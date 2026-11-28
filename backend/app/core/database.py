import os
from typing import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from backend.app.core.config import settings

# If running with sqlite in async URL, adjust for sync engine
sync_url = settings.SYNC_DATABASE_URL
if "aiosqlite" in sync_url:
    sync_url = sync_url.replace("sqlite+aiosqlite://", "sqlite://")
elif "asyncpg" in sync_url:
    sync_url = sync_url.replace("postgresql+asyncpg://", "postgresql://")

connect_args = {"check_same_thread": False} if sync_url.startswith("sqlite") else {}

engine = create_engine(sync_url, connect_args=connect_args, pool_pre_ping=True)

# Enforce foreign key constraints in SQLite
if sync_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
