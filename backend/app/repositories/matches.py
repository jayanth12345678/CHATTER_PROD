"""SQL for matches, messages, reports and blocks."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import now_utc
from app.models.chat import Block, Match, Message, Report
from app.models.connections import SavedConnection
from app.models.enums import SAFE_LANE_GENDERS, MatchStatus, ReportStatus
from app.models.sessions import AnonymousSession


class MatchRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def create(
        self,
        session_a_id: uuid.UUID,
        session_b_id: uuid.UUID,
        *,
        compatibility_score: float | None = None,
        match_summary: str | None = None,
        connection_id: uuid.UUID | None = None,
    ) -> Match:
        row = Match(
            session_a_id=session_a_id,
            session_b_id=session_b_id,
            status=MatchStatus.ACTIVE,
            started_at=now_utc(),
            last_activity_at=now_utc(),
            compatibility_score=compatibility_score,
            match_summary=match_summary,
            connection_id=connection_id,
        )
        self._db.add(row)
        await self._db.flush()
        return row

    async def get(self, match_id: uuid.UUID) -> Match | None:
        return await self._db.get(Match, match_id)

    async def get_active_for(self, session_id: uuid.UUID) -> Match | None:
        result = await self._db.execute(
            select(Match)
            .where(
                Match.status == MatchStatus.ACTIVE,
                (Match.session_a_id == session_id) | (Match.session_b_id == session_id),
            )
            .order_by(Match.started_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_active_for_update(self, session_id: uuid.UUID) -> Match | None:
        """Lock the active room so two simultaneous actions cannot interleave.

        Game invites use this to serialize the "is a board already open" check;
        without the lock, two invites in the same instant could both pass.
        """
        result = await self._db.execute(
            select(Match)
            .where(
                Match.status == MatchStatus.ACTIVE,
                (Match.session_a_id == session_id) | (Match.session_b_id == session_id),
            )
            .order_by(Match.started_at.desc())
            .limit(1)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_active_for_connection(
        self, connection_id: uuid.UUID
    ) -> Match | None:
        result = await self._db.execute(
            select(Match)
            .where(
                Match.status == MatchStatus.ACTIVE,
                Match.connection_id == connection_id,
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def latest_for_connection(
        self, connection_id: uuid.UUID
    ) -> Match | None:
        """The most recent room tied to a connection, including the Spark source.

        A saved connection is born *after* its Spark match ends, so
        `matches.connection_id` is null for that first conversation. The evidence
        snapshot must still include it.
        """
        source_match_id = (
            select(SavedConnection.source_match_id)
            .where(SavedConnection.id == connection_id)
            .scalar_subquery()
        )
        result = await self._db.execute(
            select(Match)
            .where(
                or_(
                    Match.connection_id == connection_id,
                    Match.id == source_match_id,
                )
            )
            .order_by(Match.started_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def end(
        self,
        match: Match,
        *,
        ended_by_session_id: uuid.UUID | None,
        reason: str,
    ) -> bool:
        if match.status == MatchStatus.ENDED:
            return False
        match.status = MatchStatus.ENDED
        match.ended_at = now_utc()
        match.ended_by_session_id = ended_by_session_id
        match.end_reason = reason
        await self._db.flush()
        return True

    async def touch(self, match: Match) -> None:
        match.last_activity_at = now_utc()
        await self._db.flush()

    async def add_message(
        self,
        *,
        match_id: uuid.UUID,
        sender_session_id: uuid.UUID,
        client_msg_id: str,
        body: str,
    ) -> Message:
        row = Message(
            match_id=match_id,
            sender_session_id=sender_session_id,
            client_msg_id=client_msg_id,
            body=body,
            created_at=now_utc(),
        )
        self._db.add(row)
        await self._db.flush()
        return row

    async def message_by_client_id(
        self, match_id: uuid.UUID, client_msg_id: str
    ) -> Message | None:
        result = await self._db.execute(
            select(Message).where(
                Message.match_id == match_id,
                Message.client_msg_id == client_msg_id,
            )
        )
        return result.scalar_one_or_none()

    async def history(self, match_id: uuid.UUID, limit: int = 50) -> list[Message]:
        result = await self._db.execute(
            select(Message)
            .where(Message.match_id == match_id)
            .order_by(Message.seq.desc())
            .limit(limit)
        )
        rows = list(result.scalars().all())
        rows.reverse()
        return rows

    async def add_report(
        self,
        *,
        match_id: uuid.UUID | None,
        reporter_session_id: uuid.UUID,
        reported_session_id: uuid.UUID,
        category: str,
        note: str | None,
        blocked_partner: bool,
        evidence: dict | None = None,
    ) -> Report:
        row = Report(
            match_id=match_id,
            reporter_session_id=reporter_session_id,
            reported_session_id=reported_session_id,
            category=category,
            note=note,
            blocked_partner=blocked_partner,
            evidence=evidence,
            status=ReportStatus.OPEN,
        )
        self._db.add(row)
        await self._db.flush()
        return row

    async def add_block(
        self,
        *,
        blocker_session_id: uuid.UUID,
        blocked_session_id: uuid.UUID,
    ) -> None:
        statement = (
            pg_insert(Block)
            .values(
                id=uuid.uuid4(),
                blocker_session_id=blocker_session_id,
                blocked_session_id=blocked_session_id,
                created_at=now_utc(),
            )
            .on_conflict_do_nothing(
                index_elements=["blocker_session_id", "blocked_session_id"]
            )
        )
        await self._db.execute(statement)

    async def blocked_between(self, first: uuid.UUID, second: uuid.UUID) -> bool:
        result = await self._db.execute(
            select(Block.id)
            .where(
                (
                    (Block.blocker_session_id == first)
                    & (Block.blocked_session_id == second)
                )
                | (
                    (Block.blocker_session_id == second)
                    & (Block.blocked_session_id == first)
                )
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def count_open_reports_against(
        self, session_id: uuid.UUID, *, since: datetime
    ) -> int:
        """Safe Lane excludes people with a report still awaiting review.

        This is a matching-layer signal, not a verdict. It is scoped to Safe Lane
        only so a single bad-faith report cannot silently exile someone from the
        general pool.
        """
        result = await self._db.execute(
            select(func.count(Report.id)).where(
                Report.reported_session_id == session_id,
                Report.status == ReportStatus.OPEN,
                Report.created_at >= since,
            )
        )
        return int(result.scalar_one())

    async def count_safe_lane_blocks_against(
        self, session_id: uuid.UUID, *, since: datetime
    ) -> int:
        """Distinct women/non-binary users who blocked this session.

        Gender is the stable signal here, not the blocker's current Safe Lane
        flag: turning Safe Lane off must not erase a block that already happened.
        """
        protected = [gender.value for gender in SAFE_LANE_GENDERS]
        result = await self._db.execute(
            select(func.count(func.distinct(Block.blocker_session_id)))
            .join(
                AnonymousSession,
                AnonymousSession.id == Block.blocker_session_id,
            )
            .where(
                Block.blocked_session_id == session_id,
                Block.created_at >= since,
                AnonymousSession.gender.in_(protected),
            )
        )
        return int(result.scalar_one())

    async def stale_active_matches(
        self, older_than: datetime, limit: int = 100
    ) -> list[Match]:
        result = await self._db.execute(
            select(Match)
            .where(
                Match.status == MatchStatus.ACTIVE,
                Match.last_activity_at < older_than,
            )
            .order_by(Match.last_activity_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_since(self, since: datetime) -> int:
        from sqlalchemy import func

        result = await self._db.execute(
            select(func.count(Match.id)).where(Match.started_at >= since)
        )
        return int(result.scalar_one())

    async def commit(self) -> None:
        await self._db.commit()

    async def rollback(self) -> None:
        await self._db.rollback()
