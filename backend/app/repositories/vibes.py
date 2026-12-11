"""SQL for post-chat notes, aggregated stamps, and mutual Sparks.

The rules live in `RatingService`; this module only answers concrete questions
about rows. Keeping the aggregation here means the HTTP and WebSocket paths see
exactly the same stamp ordering and daily counters.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import now_utc
from app.models.chat import Match, Message, Report
from app.models.enums import MatchStatus, VibeVerdict
from app.models.vibes import Spark, VibeRating, VibeRatingTag


class VibeRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def rating_for(
        self, match_id: uuid.UUID, rater_session_id: uuid.UUID
    ) -> VibeRating | None:
        result = await self._db.execute(
            select(VibeRating).where(
                VibeRating.match_id == match_id,
                VibeRating.rater_session_id == rater_session_id,
            )
        )
        return result.scalar_one_or_none()

    async def tags_for(self, rating_id: uuid.UUID) -> list[str]:
        result = await self._db.execute(
            select(VibeRatingTag.tag)
            .where(VibeRatingTag.rating_id == rating_id)
            .order_by(VibeRatingTag.tag)
        )
        return list(result.scalars().all())

    async def add_rating(
        self,
        *,
        match_id: uuid.UUID,
        rater_session_id: uuid.UUID,
        ratee_session_id: uuid.UUID,
        verdict: VibeVerdict,
        tags: list[str],
    ) -> VibeRating:
        row = VibeRating(
            match_id=match_id,
            rater_session_id=rater_session_id,
            ratee_session_id=ratee_session_id,
            verdict=verdict,
        )
        self._db.add(row)
        await self._db.flush()
        for tag in tags:
            self._db.add(VibeRatingTag(rating_id=row.id, tag=tag))
        await self._db.flush()
        return row

    async def message_counts(self, match_id: uuid.UUID) -> dict[uuid.UUID, int]:
        result = await self._db.execute(
            select(Message.sender_session_id, func.count(Message.seq))
            .where(Message.match_id == match_id)
            .group_by(Message.sender_session_id)
        )
        return {row[0]: int(row[1]) for row in result.all()}

    async def match_has_report(self, match_id: uuid.UUID) -> bool:
        result = await self._db.execute(
            select(Report.id).where(Report.match_id == match_id).limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def completed_match_count(self, session_id: uuid.UUID) -> int:
        result = await self._db.execute(
            select(func.count(Match.id)).where(
                Match.status == MatchStatus.ENDED,
                (Match.session_a_id == session_id)
                | (Match.session_b_id == session_id),
            )
        )
        return int(result.scalar_one())

    async def rating_count_since(
        self, rater_session_id: uuid.UUID, since: datetime
    ) -> int:
        result = await self._db.execute(
            select(func.count(VibeRating.id)).where(
                VibeRating.rater_session_id == rater_session_id,
                VibeRating.created_at >= since,
            )
        )
        return int(result.scalar_one())

    async def stamp_rows(
        self, ratee_session_id: uuid.UUID, *, since: datetime
    ) -> list[tuple[str, datetime]]:
        """Old rows are excluded here so the display query stays bounded."""
        result = await self._db.execute(
            select(VibeRatingTag.tag, VibeRating.created_at)
            .join(VibeRating, VibeRating.id == VibeRatingTag.rating_id)
            .where(
                VibeRating.ratee_session_id == ratee_session_id,
                VibeRating.created_at >= since,
            )
        )
        return [(row[0], row[1]) for row in result.all()]

    async def spark_for_match(self, match_id: uuid.UUID) -> Spark | None:
        result = await self._db.execute(
            select(Spark).where(Spark.match_id == match_id)
        )
        return result.scalar_one_or_none()

    async def active_spark_for_session(
        self, session_id: uuid.UUID
    ) -> Spark | None:
        result = await self._db.execute(
            select(Spark)
            .where(
                Spark.expires_at > now_utc(),
                (Spark.session_a_id == session_id)
                | (Spark.session_b_id == session_id),
            )
            .order_by(Spark.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def add_spark(
        self,
        *,
        match_id: uuid.UUID,
        session_a_id: uuid.UUID,
        session_b_id: uuid.UUID,
        expires_at: datetime,
    ) -> tuple[Spark | None, bool]:
        """Idempotent: a retried second rating never creates two Sparks.

        The boolean tells the caller whether this attempt should publish the
        event, so a retry cannot double-notify either person.
        """
        statement = (
            pg_insert(Spark)
            .values(
                id=uuid.uuid4(),
                match_id=match_id,
                session_a_id=session_a_id,
                session_b_id=session_b_id,
                expires_at=expires_at,
                created_at=now_utc(),
            )
            .on_conflict_do_nothing(index_elements=["match_id"])
            .returning(Spark.id)
        )
        result = await self._db.execute(statement)
        spark_id = result.scalar_one_or_none()
        if spark_id is None:
            return await self.spark_for_match(match_id), False
        return await self._db.get(Spark, spark_id), True

    async def commit(self) -> None:
        await self._db.commit()
