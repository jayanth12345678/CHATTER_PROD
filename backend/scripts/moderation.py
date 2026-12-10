"""Human safety review, by CLI.

    python -m scripts.moderation list
    python -m scripts.moderation list --status open --limit 50
    python -m scripts.moderation resolve <report-id> --reviewed
    python -m scripts.moderation resolve <report-id> --dismissed --ban
    python -m scripts.moderation ban <session-id>

This is deliberately not exposed over HTTP. Run it on the host with the same
environment as the API. Resolving is a human decision; the service never decides
a report on its own.
"""

from __future__ import annotations

import argparse
import asyncio
import uuid

from app.core.logging import configure_logging
from app.db.redis import close_redis, get_redis
from app.db.session import dispose_engine, get_session_factory
from app.models.enums import EndReason, ReportStatus
from app.repositories.matches import MatchRepository
from app.repositories.moderation import ModerationRepository
from app.repositories.sessions import SessionRepository
from app.services.match_lifecycle import MatchLifecycle


def _short(value) -> str:
    return "—" if value is None else str(value)


async def list_reports(status: ReportStatus | None, limit: int) -> None:
    async with get_session_factory()() as db:
        reports = await ModerationRepository(db).list_reports(
            status=status, limit=limit
        )
        if not reports:
            print("No reports.")
            return
        for report in reports:
            print(
                f"{report.created_at.isoformat()}  {report.id}  "
                f"{report.category:<12}  status={report.status.value:<10}  "
                f"blocked={report.blocked_partner}  "
                f"match={_short(report.match_id)}  "
                f"reporter={_short(report.reporter_session_id)}  "
                f"reported={_short(report.reported_session_id)}"
            )
            if report.note:
                print(f"    note: {report.note}")


async def _ban(db, session_id: uuid.UUID) -> bool:
    session = await SessionRepository(db).get_by_id(session_id)
    if session is None:
        print(f"Session {session_id} does not exist.")
        return False
    match = await MatchRepository(db).get_active_for(session_id)
    if match is not None:
        await MatchLifecycle(get_redis()).end(
            db,
            match,
            by_session_id=None,
            reason=EndReason.BLOCKED.value,
        )
    await SessionRepository(db).ban(session, reason="moderation")
    await db.commit()
    print(f"Banned session {session_id}.")
    return True


async def resolve(report_id: uuid.UUID, status: ReportStatus, ban: bool) -> None:
    async with get_session_factory()() as db:
        repo = ModerationRepository(db)
        report = await repo.get_report(report_id)
        if report is None:
            print(f"Report {report_id} does not exist.")
            return
        await repo.resolve(report, status)
        await db.commit()
        print(f"Report {report_id} marked {status.value}.")
        if ban:
            if report.reported_session_id is None:
                print("Reported session no longer exists; nothing to ban.")
            else:
                await _ban(db, report.reported_session_id)


async def ban(session_id: uuid.UUID) -> None:
    async with get_session_factory()() as db:
        await _ban(db, session_id)


def _uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Not a UUID: {value}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Review reports and ban anonymous sessions."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    list_cmd = sub.add_parser("list", help="List reports, oldest first.")
    list_cmd.add_argument(
        "--status",
        choices=[status.value for status in ReportStatus],
        default=ReportStatus.OPEN.value,
    )
    list_cmd.add_argument("--limit", type=int, default=25)

    resolve_cmd = sub.add_parser("resolve", help="Mark a report reviewed or dismissed.")
    resolve_cmd.add_argument("report_id", type=_uuid)
    outcome = resolve_cmd.add_mutually_exclusive_group(required=True)
    outcome.add_argument("--reviewed", action="store_true")
    outcome.add_argument("--dismissed", action="store_true")
    resolve_cmd.add_argument(
        "--ban", action="store_true", help="Also ban the reported session."
    )

    ban_cmd = sub.add_parser("ban", help="Ban a session and end its active match.")
    ban_cmd.add_argument("session_id", type=_uuid)

    args = parser.parse_args()
    configure_logging()
    asyncio.run(_run(args))


async def _run(args) -> None:
    try:
        if args.command == "list":
            await list_reports(ReportStatus(args.status), args.limit)
        elif args.command == "resolve":
            status = ReportStatus.REVIEWED if args.reviewed else ReportStatus.DISMISSED
            await resolve(args.report_id, status, args.ban)
        else:
            await ban(args.session_id)
    finally:
        await close_redis()
        await dispose_engine()


if __name__ == "__main__":
    main()
