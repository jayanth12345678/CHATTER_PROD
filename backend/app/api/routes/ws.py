"""The single WebSocket entry point. Thin: parse, delegate, reply."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import suppress
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import now_utc
from app.db.redis import get_redis
from app.db.session import get_session_factory
from app.models.chat import Match
from app.models.sessions import AnonymousSession
from app.realtime.channels import publish, room_channel, user_channel
from app.realtime.connection import SessionConnection
from app.realtime.envelope import decode
from app.realtime.hub import PubSubHub
from app.schemas import (
    PAYLOAD_MODELS,
    GameAnswerPayload,
    GameCellPayload,
    GameChoosePayload,
    GameDrawPayload,
    GameDoodleGuessPayload,
    GameDoodleLivePayload,
    GameDoodleRoundPayload,
    GameDoodleStrokePayload,
    GameFlagPayload,
    GameGuessPayload,
    GameIdPayload,
    GameInvitePayload,
    GameMovePayload,
    GameNhieAnswerPayload,
    GameUnoModePayload,
    GameUnoPlayPayload,
    GameVotePayload,
    GameWritePayload,
    HelloPayload,
    MessagePayload,
    RatedView,
    VibeRatePayload,
)
from app.services.chat_service import ChatService
from app.services.disconnect_grace import (
    schedule_disconnect_check,
    schedule_queue_disconnect_check,
)
from app.services.game_service import GameService
from app.services.legal_service import LegalService
from app.services.matchmaking_service import MatchmakingService
from app.services.presence_service import PresenceService
from app.services.rating_service import RatingService
from app.services.session_service import SessionService
from app.settings import get_settings

logger = logging.getLogger("chatter.ws")
router = APIRouter()

HELLO_TIMEOUT_SECONDS = 15
IDLE_TIMEOUT_SECONDS = 65
MAX_INVALID_FRAMES = 10


async def _receive_frame(
    websocket: WebSocket, connection: SessionConnection, timeout: float
) -> str | None:
    """Wait for a client frame or a server-initiated close, whichever happens first."""
    receive_task = asyncio.create_task(websocket.receive_text())
    closed_task = asyncio.create_task(connection.wait_closed())
    done, pending = await asyncio.wait(
        {receive_task, closed_task},
        timeout=timeout,
        return_when=asyncio.FIRST_COMPLETED,
    )
    for task in pending:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    if closed_task in done:
        return None
    if receive_task not in done:
        raise TimeoutError
    return receive_task.result()


async def _record_invalid(
    connection: SessionConnection, message: str, seq: int | None = None
) -> bool:
    count = connection.register_invalid_frame()
    await connection.send_error("VALIDATION_ERROR", message, for_seq=seq)
    if count >= MAX_INVALID_FRAMES:
        await connection.close(4006, "Too many invalid frames.")
        return False
    return True


async def _rating_fields(
    db: AsyncSession, match: Match, session_id: uuid.UUID
) -> dict[str, Any]:
    """Eligibility is decided per recipient, not shared through the room event."""
    eligibility = await RatingService().eligibility(db, match, session_id)
    fields: dict[str, Any] = {"rating_eligible": eligibility.eligible}
    if not eligibility.eligible and eligibility.reason:
        fields["rating_reason"] = eligibility.reason
    return fields


async def _send_hello(connection: SessionConnection, session: AnonymousSession) -> None:
    services = MatchmakingService()
    async with get_session_factory()() as db:
        consent_current, _ = await LegalService().consent_status(db, session.id)
        snapshot = await services.snapshot(db, session.id)
    connection.consent_current = consent_current

    active = None
    if snapshot is not None:
        active = {
            "match_id": snapshot.match.id,
            "started_at": snapshot.match.started_at,
            "partner": snapshot.partner_payload(),
            "context": snapshot.context_payload(),
        }
        game = await GameService(connection.redis).open_for_match(
            db, snapshot.match.id, viewer_session_id=session.id
        )
        if game is not None:
            active["game"] = game
    await connection.send_event(
        "hello.ack",
        {
            "server_time": now_utc(),
            "session": {
                "display_name": session.display_name,
                "id": session.id,
            },
            "consent_current": consent_current,
            "active_match": active,
        },
    )
    if snapshot is not None:
        await connection.activate(snapshot, resumed=True)
        return

    try:
        queue_status = await services.queue_status(session.id)
    except RedisError:
        logger.warning("could not restore queue state", exc_info=True)
        return
    if queue_status is None:
        return

    online_count = await PresenceService(connection.redis).online_count_safe()
    await connection.send_event(
        "queue.joined",
        {
            "position": queue_status.position,
            "queued_at": queue_status.queued_at,
            "online_count": online_count,
        },
    )


async def _dispatch(
    connection: SessionConnection,
    session: AnonymousSession,
    event_type: str,
    payload: Any,
    client_seq: int,
) -> bool:
    redis = get_redis()
    presence = PresenceService(redis)
    matchmaking = MatchmakingService()
    chat = ChatService(redis)
    ratings = RatingService(redis)
    games = GameService(redis)
    settings = get_settings()

    try:
        if event_type == "queue.join" and not settings.feature_matching_enabled:
            raise AppError(
                "FEATURE_DISABLED",
                "Matching is paused for a moment. Try again shortly.",
                status_code=503,
                retryable=True,
            )
        if (
            event_type in {"chat.message", "chat.typing"}
            and not settings.feature_chat_enabled
        ):
            raise AppError(
                "FEATURE_DISABLED",
                "New messages are paused for a moment. You can still leave or report.",
                status_code=503,
                retryable=True,
            )

        if event_type == "ping":
            try:
                refreshed = await presence.heartbeat(
                    session.id, connection.connection_id
                )
            except RedisError:
                logger.warning("presence heartbeat failed", exc_info=True)
                await connection.send_error(
                    "SERVICE_UNAVAILABLE",
                    "Presence is briefly unavailable.",
                    retryable=True,
                )
                return True
            if not refreshed:
                await connection.close(4005, "Replaced by a newer connection.")
                return False
            await connection.send_event("pong", {"server_time": now_utc()})
            if connection.room_id is None:
                async with get_session_factory()() as db:
                    snapshot = await matchmaking.snapshot(db, session.id)
                if snapshot is not None:
                    await connection.activate(snapshot, resumed=False)
            return True

        if event_type == "queue.join":
            async with get_session_factory()() as db:
                result = await matchmaking.join_queue(db, session)
                snapshot = None
                position = 0
                online_count = 0
                if result.match_id is not None:
                    snapshot = await matchmaking.snapshot(db, session.id)
                else:
                    status = await matchmaking.queue_status(session.id)
                    position = status.position if status else 0
                    queued_at = status.queued_at if status else now_utc()
                    online_count = await presence.online_count_safe()

            await connection.send_ack(client_seq, event_type)
            if result.match_id is not None:
                if snapshot is None:
                    await connection.send_error(
                        "NO_MATCH",
                        "That match is no longer available.",
                        for_seq=client_seq,
                    )
                    return True
                await connection.activate(snapshot, resumed=result.resumed)
            else:
                await connection.send_event(
                    "queue.joined",
                    {
                        "position": position,
                        "queued_at": queued_at,
                        "online_count": online_count,
                    },
                )
            return True

        if event_type == "queue.leave":
            if connection.room_id is not None:
                await connection.send_error(
                    "ALREADY_MATCHED",
                    "You are already in a chat.",
                    for_seq=client_seq,
                )
                return True
            await matchmaking.leave_queue(session)
            await connection.send_ack(client_seq, event_type)
            await connection.send_event("queue.left", {})
            return True

        if event_type == "chat.message":
            assert isinstance(payload, MessagePayload)
            async with get_session_factory()() as db:
                message, _ = await chat.send_message(db, session, payload)
            await connection.send_ack(client_seq, event_type)
            await connection.send_chat_message(message)
            return True

        if event_type == "chat.typing":
            async with get_session_factory()() as db:
                await chat.set_typing(
                    db, session, is_typing=bool(getattr(payload, "is_typing", False))
                )
            return True

        if event_type == "chat.end":
            async with get_session_factory()() as db:
                match = await chat.end(db, session)
                rating_fields = await _rating_fields(db, match, session.id)
            await connection.send_ack(client_seq, event_type)
            await connection.send_event(
                "chat.ended",
                {
                    "match_id": match.id,
                    "reason": "left",
                    "by": "you",
                    "ended_at": match.ended_at or now_utc(),
                    "from_connection": match.connection_id is not None,
                    **rating_fields,
                },
            )
            connection.finish_match_local()
            return True

        if event_type == "chat.report":
            async with get_session_factory()() as db:
                match = await chat.report(
                    db,
                    session,
                    category=payload.category,
                    note=payload.note,
                    block=bool(payload.block),
                )
                rating_fields = await _rating_fields(db, match, session.id)
            await connection.send_ack(client_seq, event_type)
            await connection.send_event(
                "chat.ended",
                {
                    "match_id": match.id,
                    "reason": "reported",
                    "by": "you",
                    "ended_at": match.ended_at or now_utc(),
                    "from_connection": match.connection_id is not None,
                    **rating_fields,
                },
            )
            connection.finish_match_local()
            return True

        if event_type == "chat.block":
            async with get_session_factory()() as db:
                match = await chat.block(db, session)
                rating_fields = await _rating_fields(db, match, session.id)
            await connection.send_ack(client_seq, event_type)
            await connection.send_event(
                "chat.ended",
                {
                    "match_id": match.id,
                    "reason": "blocked",
                    "by": "you",
                    "ended_at": match.ended_at or now_utc(),
                    "from_connection": match.connection_id is not None,
                    **rating_fields,
                },
            )
            connection.finish_match_local()
            return True

        if event_type == "vibe.rate":
            assert isinstance(payload, VibeRatePayload)
            async with get_session_factory()() as db:
                note = await ratings.rate(db, session, payload)
            await connection.send_ack(client_seq, event_type)
            rated = RatedView(
                match_id=note.match_id,
                verdict=note.verdict,
                tags=note.tags,
                already_rated=note.already_rated,
            ).model_dump(mode="json")
            if note.spark is not None:
                rated["spark"] = {
                    "match_id": note.match_id,
                    "partner_name": note.partner_name,
                    "expires_at": note.spark.expires_at,
                }
            await connection.send_event("vibe.rated", rated)
            return True

        if event_type == "game.invite":
            assert isinstance(payload, GameInvitePayload)
            async with get_session_factory()() as db:
                await games.invite(
                    db, session, game_type=payload.game, tone=payload.tone
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type in {"game.accept", "game.decline", "game.leave"}:
            assert isinstance(payload, GameIdPayload)
            async with get_session_factory()() as db:
                if event_type == "game.accept":
                    await games.accept(db, session, payload.game_id)
                elif event_type == "game.decline":
                    await games.decline(db, session, payload.game_id)
                else:
                    await games.leave(db, session, payload.game_id)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.move":
            assert isinstance(payload, GameMovePayload)
            async with get_session_factory()() as db:
                await games.move(db, session, payload.game_id, payload.column)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.cell":
            assert isinstance(payload, GameCellPayload)
            async with get_session_factory()() as db:
                await games.play_cell(db, session, payload.game_id, payload.cell)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.vote":
            assert isinstance(payload, GameVotePayload)
            async with get_session_factory()() as db:
                await games.vote(db, session, payload.game_id, payload.format)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.flag":
            assert isinstance(payload, GameFlagPayload)
            async with get_session_factory()() as db:
                await games.flag(db, session, payload.game_id, payload.choice)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.write":
            assert isinstance(payload, GameWritePayload)
            async with get_session_factory()() as db:
                await games.write(db, session, payload.game_id, payload.statements)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.guess":
            assert isinstance(payload, GameGuessPayload)
            async with get_session_factory()() as db:
                await games.guess(
                    db, session, payload.game_id, payload.statement_id
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.uno.mode":
            assert isinstance(payload, GameUnoModePayload)
            async with get_session_factory()() as db:
                await games.uno_mode(
                    db, session, payload.game_id, payload.mode
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.uno.play":
            assert isinstance(payload, GameUnoPlayPayload)
            async with get_session_factory()() as db:
                await games.uno_play(
                    db,
                    session,
                    payload.game_id,
                    payload.card_id,
                    color=payload.color,
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.uno.draw":
            assert isinstance(payload, GameIdPayload)
            async with get_session_factory()() as db:
                await games.uno_draw(db, session, payload.game_id)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.uno.pass":
            assert isinstance(payload, GameIdPayload)
            async with get_session_factory()() as db:
                await games.uno_pass(db, session, payload.game_id)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.nhie.answer":
            assert isinstance(payload, GameNhieAnswerPayload)
            async with get_session_factory()() as db:
                await games.nhie_answer(
                    db, session, payload.game_id, payload.answer
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.nhie.next":
            assert isinstance(payload, GameIdPayload)
            async with get_session_factory()() as db:
                await games.nhie_next(db, session, payload.game_id)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.resolve":
            assert isinstance(payload, GameIdPayload)
            async with get_session_factory()() as db:
                await games.resolve_vote(db, session, payload.game_id)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.draw":
            assert isinstance(payload, GameDrawPayload)
            async with get_session_factory()() as db:
                await games.draw(db, session, payload.game_id, payload.mode)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.choose":
            assert isinstance(payload, GameChoosePayload)
            async with get_session_factory()() as db:
                await games.choose(
                    db,
                    session,
                    payload.game_id,
                    prompt_id=payload.prompt_id,
                    custom_text=payload.custom_text,
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.answer":
            assert isinstance(payload, GameAnswerPayload)
            async with get_session_factory()() as db:
                await games.answer(db, session, payload.game_id, text=payload.text)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.pass":
            assert isinstance(payload, GameIdPayload)
            async with get_session_factory()() as db:
                await games.pass_round(db, session, payload.game_id)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.nudge":
            assert isinstance(payload, GameIdPayload)
            async with get_session_factory()() as db:
                await games.nudge(db, session, payload.game_id)
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.doodle.live":
            assert isinstance(payload, GameDoodleLivePayload)
            async with get_session_factory()() as db:
                await games.doodle_live(
                    db,
                    session,
                    payload.game_id,
                    round_number=payload.round,
                    stroke_id=payload.stroke_id,
                    seq=payload.seq,
                    color=payload.color,
                    width=payload.width,
                    tool=payload.tool,
                    points=payload.points,
                )
            # Live chunks are fire-and-forget; an ack per pointer frame would
            # double the wire traffic for no benefit.
            return True

        if event_type == "game.doodle.stroke":
            assert isinstance(payload, GameDoodleStrokePayload)
            async with get_session_factory()() as db:
                await games.doodle_stroke(
                    db,
                    session,
                    payload.game_id,
                    round_number=payload.round,
                    stroke_id=payload.stroke_id,
                    color=payload.color,
                    width=payload.width,
                    tool=payload.tool,
                    points=payload.points,
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type in {"game.doodle.undo", "game.doodle.clear"}:
            assert isinstance(payload, GameDoodleRoundPayload)
            async with get_session_factory()() as db:
                if event_type == "game.doodle.undo":
                    await games.doodle_undo(
                        db,
                        session,
                        payload.game_id,
                        round_number=payload.round,
                    )
                else:
                    await games.doodle_clear(
                        db,
                        session,
                        payload.game_id,
                        round_number=payload.round,
                    )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.doodle.guess":
            assert isinstance(payload, GameDoodleGuessPayload)
            async with get_session_factory()() as db:
                await games.doodle_guess(
                    db,
                    session,
                    payload.game_id,
                    round_number=payload.round,
                    text=payload.text,
                )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type in {"game.doodle.skip", "game.doodle.next"}:
            assert isinstance(payload, GameDoodleRoundPayload)
            async with get_session_factory()() as db:
                if event_type == "game.doodle.skip":
                    await games.doodle_skip(
                        db,
                        session,
                        payload.game_id,
                        round_number=payload.round,
                    )
                else:
                    await games.doodle_next(
                        db,
                        session,
                        payload.game_id,
                        round_number=payload.round,
                    )
            await connection.send_ack(client_seq, event_type)
            return True

        if event_type == "game.doodle.peek":
            assert isinstance(payload, GameDoodleRoundPayload)
            async with get_session_factory()() as db:
                await games.doodle_peek(
                    db,
                    session,
                    payload.game_id,
                    round_number=payload.round,
                )
            await connection.send_ack(client_seq, event_type)
            return True

        await connection.send_error(
            "UNKNOWN_EVENT",
            "That event is not part of the protocol.",
            for_seq=client_seq,
        )
        return True

    except AppError as exc:
        if exc.code == "CONSENT_REQUIRED":
            connection.consent_current = False
        await connection.send_error(
            exc.code,
            exc.message,
            for_seq=client_seq,
            retryable=exc.retryable,
            retry_after_ms=exc.retry_after_ms,
            details=exc.details,
        )
        if exc.code in {"UNAUTHORIZED", "NOT_AUTHENTICATED"}:
            await connection.close(4002, "Session ended.")
            return False
        if exc.code == "SERVICE_UNAVAILABLE":
            await connection.close(1013, "Service unavailable.")
            return False
        return True
    except RedisError:
        logger.exception("redis failure while handling websocket event")
        await connection.send_error(
            "SERVICE_UNAVAILABLE",
            "The realtime service is briefly unavailable.",
            for_seq=client_seq,
            retryable=True,
        )
        await connection.close(1013, "Service unavailable.")
        return False
    except SQLAlchemyError:
        logger.exception("database failure while handling websocket event")
        await connection.send_error(
            "INTERNAL",
            "Something went wrong. Try again.",
            for_seq=client_seq,
            retryable=True,
        )
        return True
    except Exception:
        logger.exception("unhandled websocket event error")
        await connection.send_error(
            "INTERNAL",
            "Something went wrong. Try again.",
            for_seq=client_seq,
            retryable=True,
        )
        return True


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    settings = get_settings()
    await websocket.accept()

    origin = websocket.headers.get("origin")
    if origin and origin not in settings.ws_origin_list:
        await websocket.close(code=4002, reason="Origin not allowed.")
        return

    token = websocket.cookies.get(settings.session_cookie_name)
    try:
        async with get_session_factory()() as db:
            session = await SessionService().authenticate(db, token)
    except SQLAlchemyError:
        logger.exception("websocket authentication database failure")
        await websocket.close(code=1013, reason="Service unavailable.")
        return

    if session is None:
        await websocket.close(code=4002, reason="Session missing or expired.")
        return

    hub: PubSubHub | None = getattr(websocket.app.state, "hub", None)
    if hub is None:
        await websocket.close(code=1013, reason="Service unavailable.")
        return

    redis = get_redis()
    presence = PresenceService(redis)
    connection = SessionConnection(
        websocket=websocket,
        session_id=session.id,
        display_name=session.display_name,
        hub=hub,
        redis=redis,
    )
    hub.register(connection)
    await connection.start()
    room_at_disconnect: uuid.UUID | None = None

    try:
        old_owner = await presence.claim_owner(session.id, connection.connection_id)
        await presence.mark_online(session.id)
        if old_owner and old_owner != connection.connection_id:
            await publish(
                redis,
                user_channel(session.id),
                "session.replaced",
                {
                    "replaced_by": connection.connection_id,
                    "connection_id": old_owner,
                },
            )

        try:
            first_raw = await _receive_frame(
                websocket, connection, timeout=HELLO_TIMEOUT_SECONDS
            )
        except TimeoutError:
            await connection.close(4001, "Send hello first.")
            return
        if first_raw is None:
            return
        if len(first_raw.encode("utf-8")) > settings.max_ws_frame_bytes:
            await connection.close(4006, "Frame too large.")
            return
        try:
            first = decode(first_raw)
            if first.type != "hello":
                raise ValueError("first frame must be hello")
            HelloPayload.model_validate(first.payload)
        except (ValidationError, ValueError):
            await connection.close(4006, "The first frame must be hello.")
            return

        try:
            await _send_hello(connection, session)
        except Exception:
            logger.exception("hello handshake failed")
            await connection.send_error(
                "INTERNAL", "Could not restore your session. Try reconnecting."
            )
            await connection.close(1013, "Service unavailable.")
            return

        while True:
            try:
                raw = await _receive_frame(
                    websocket, connection, timeout=IDLE_TIMEOUT_SECONDS
                )
            except TimeoutError:
                await connection.close(4001, "Idle timeout.")
                break
            if raw is None:
                break

            if len(raw.encode("utf-8")) > settings.max_ws_frame_bytes:
                if not await _record_invalid(connection, "Frame exceeds 16 KiB."):
                    break
                continue

            try:
                envelope = decode(raw)
            except ValidationError:
                if not await _record_invalid(connection, "Malformed envelope."):
                    break
                continue

            if envelope.type == "hello":
                await connection.send_error(
                    "VALIDATION_ERROR",
                    "hello may only be sent once.",
                    for_seq=envelope.seq,
                )
                continue

            model = PAYLOAD_MODELS.get(envelope.type)
            if model is None:
                await connection.send_error(
                    "UNKNOWN_EVENT",
                    "That event is not part of the protocol.",
                    for_seq=envelope.seq,
                )
                continue

            try:
                payload = model.model_validate(envelope.payload)
            except ValidationError as exc:
                detail = exc.errors(include_url=False)
                first_error = detail[0]["msg"] if detail else "Invalid payload."
                if not await _record_invalid(
                    connection, str(first_error), seq=envelope.seq
                ):
                    break
                continue

            keep_open = await _dispatch(
                connection, session, envelope.type, payload, envelope.seq
            )
            if not keep_open:
                break

    except WebSocketDisconnect:
        pass
    except RedisError:
        logger.exception("redis failure in websocket lifecycle")
        await connection.close(1013, "Service unavailable.")
    except Exception:
        logger.exception("websocket lifecycle failed")
        await connection.close(1011, "Server error.")
    finally:
        room_at_disconnect = connection.room_id
        hub.unregister(connection)
        released = False
        try:
            released = await presence.release(session.id, connection.connection_id)
        except RedisError:
            logger.warning("presence release failed", exc_info=True)

        if released:
            if room_at_disconnect is not None:
                try:
                    await publish(
                        redis,
                        room_channel(room_at_disconnect),
                        "presence.update",
                        {
                            "online": False,
                            "grace_seconds": settings.match_disconnect_grace_seconds,
                        },
                    )
                except RedisError:
                    logger.warning("presence fan-out failed", exc_info=True)
                schedule_disconnect_check(
                    session.id,
                    room_at_disconnect,
                    grace_seconds=settings.match_disconnect_grace_seconds,
                )
            else:
                # Keep the wait position through a refresh. A closed tab is
                # removed by the grace check so it cannot hold a match open.
                schedule_queue_disconnect_check(
                    session.id,
                    grace_seconds=settings.queue_disconnect_grace_seconds,
                )

        await connection.close(1000, "Closed.")
