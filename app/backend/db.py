"""
Postgres-backed multi-user storage via SQLAlchemy. Every table is keyed by
phone_number, so each person's profile, decision history, and Drive
connection are actually isolated from each other, not just different
snapshots of one shared file.

Schema changes flow through Alembic migrations (see migrations/), not
auto-create-all -- this is real, ongoing product infrastructure now, not a
throwaway hackathon store.
"""

import os
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


@contextmanager
def get_session():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
