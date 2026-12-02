"""SQLAlchemy ORM models -- one table per concept, matching the original SQLite schema."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from db import Base


class Profile(Base):
    __tablename__ = "profiles"

    phone_number: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    agent_name: Mapped[str | None] = mapped_column(String)
    age: Mapped[int | None] = mapped_column(Integer)
    gender: Mapped[str | None] = mapped_column(String)
    current_role: Mapped[str | None] = mapped_column(String)
    location: Mapped[str | None] = mapped_column(String)
    stated_goals: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


class Decision(Base):
    __tablename__ = "decisions"

    # surrogate ordering key -- Postgres gives no ordering guarantee without
    # an explicit sort column (unlike SQLite's incidental rowid), and
    # decisions must render in the order they were added
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone_number: Mapped[str] = mapped_column(String, nullable=False, index=True)
    id: Mapped[str] = mapped_column(String, nullable=False)
    year: Mapped[int | None] = mapped_column(Integer)
    situation: Mapped[str | None] = mapped_column(Text)
    choice: Mapped[str | None] = mapped_column(Text)
    reasoning_at_time: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(Text)
    satisfaction: Mapped[str | None] = mapped_column(String)
    reflection: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String)

    __table_args__ = (UniqueConstraint("phone_number", "id", name="uq_decisions_phone_id"),)


class DriveToken(Base):
    __tablename__ = "drive_tokens"

    phone_number: Mapped[str] = mapped_column(String, primary_key=True)
    token_json: Mapped[str] = mapped_column(Text, nullable=False)


class IngestedDriveFile(Base):
    __tablename__ = "ingested_drive_files"

    phone_number: Mapped[str] = mapped_column(String, primary_key=True)
    file_id: Mapped[str] = mapped_column(String, primary_key=True)


class Recommendation(Base):
    __tablename__ = "recommendations"

    phone_number: Mapped[str] = mapped_column(String, primary_key=True)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dilemma: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
