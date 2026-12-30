from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import settings

engine = create_async_engine(settings().ai_database_url, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: TIMESTAMP(timezone=True), dict[str, Any]: JSONB}


class AiReview(Base):
    """One per request: the unique key is what makes the button one-shot."""

    __tablename__ = "ai_review"
    __table_args__ = (UniqueConstraint("request_type", "request_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    request_type: Mapped[str] = mapped_column(String(20))
    request_id: Mapped[str] = mapped_column(String(64))
    requested_by_user_id: Mapped[str] = mapped_column(String(64))
    # QUEUED → RUNNING → COMPLETED | FAILED
    status: Mapped[str] = mapped_column(String(12), default="QUEUED")
    # The snapshot aggregate-service sent, and the reviewer's language.
    input: Mapped[dict[str, Any]]
    language: Mapped[str] = mapped_column(String(8))

    score: Mapped[int | None]
    recommendation: Mapped[str | None] = mapped_column(String(16))
    # Claude's findings plus the checks the score was computed from.
    result: Mapped[dict[str, Any] | None]
    error: Mapped[str | None] = mapped_column(Text)
    model_id: Mapped[str | None] = mapped_column(String(128))
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)

    created_at: Mapped[datetime] = mapped_column(default=now)
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]


async def create_tables() -> None:
    # One table; move to Alembic once its shape starts changing.
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
