"""Internal moderation dashboard, protected by a Basic password.

This is an operator surface, not a user surface. It is disabled (404) unless
`MODERATION_ADMIN_TOKEN` is set, never appears in the public OpenAPI schema, and
serves a tiny server-owned HTML/JS client that talks only to these JSON routes.
No report text is rendered with `innerHTML`, so a hostile message cannot inject
script into the moderator's browser. State-changing calls require a double-submit
CSRF cookie plus a custom header, which a cross-origin form cannot forge.
"""

from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.api.deps import DbSession
from app.core.errors import AppError, not_found
from app.core.security import now_utc
from app.db.redis import get_redis
from app.models.enums import ReportStatus
from app.repositories.moderation import ModerationRepository
from app.schemas import (
    ModerationActionView,
    ModerationQueueView,
    ModerationResolveRequest,
    ModerationResolvedView,
)
from app.services.moderation_service import ModerationService
from app.settings import get_settings

router = APIRouter(prefix="/internal/moderation", tags=["internal"])
_basic = HTTPBasic(auto_error=False)
CSRF_COOKIE = "chatter_mod_csrf"


async def require_moderator(
    credentials: HTTPBasicCredentials | None = Depends(_basic),
) -> str:
    token = get_settings().moderation_admin_token
    if not token:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    if credentials is None or not secrets.compare_digest(
        credentials.password, token
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Moderator credentials required.",
            headers={"WWW-Authenticate": 'Basic realm="Chatter moderation"'},
        )
    return credentials.username or "moderator"


def _parse_status(raw: str) -> ReportStatus | None:
    if raw == "all":
        return None
    try:
        return ReportStatus(raw)
    except ValueError as exc:
        raise AppError(
            "VALIDATION_ERROR",
            "status must be open, reviewed, dismissed or all.",
            status_code=422,
        ) from exc


def _require_csrf(request: Request) -> None:
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get("x-moderation-csrf", "")
    if not cookie or not secrets.compare_digest(cookie, header):
        raise AppError(
            "FORBIDDEN",
            "Missing or stale moderation form token. Refresh and try again.",
            status_code=403,
        )


@router.get("", response_class=HTMLResponse, include_in_schema=False)
async def dashboard(_: str = Depends(require_moderator)) -> HTMLResponse:
    settings = get_settings()
    csrf = secrets.token_urlsafe(32)
    response = HTMLResponse(
        _PAGE,
        headers={
            "Cache-Control": "no-store",
            "X-Robots-Tag": "noindex, nofollow",
            "Content-Security-Policy": (
                "default-src 'self'; script-src 'self'; style-src 'self' "
                "'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            ),
        },
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="strict",
        path="/internal/moderation",
    )
    return response


@router.get("/app.js", include_in_schema=False)
async def dashboard_script(_: str = Depends(require_moderator)) -> Response:
    return Response(
        _SCRIPT,
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
    )


@router.get("/api/reports", response_model=ModerationQueueView)
async def list_reports(
    db: DbSession,
    _: str = Depends(require_moderator),
    status_filter: str = Query(default="open", alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ModerationQueueView:
    """The queue. `open` is the default so a moderator sees the backlog first."""
    parsed = _parse_status(status_filter)
    reports, open_count = await ModerationService(get_redis()).queue(
        db, status=parsed, limit=limit, offset=offset
    )
    return ModerationQueueView(
        reports=reports,
        open_count=open_count,
        server_time=now_utc(),
    )


@router.post("/api/reports/{report_id}/resolve", response_model=ModerationResolvedView)
async def resolve_report(
    report_id: uuid.UUID,
    payload: ModerationResolveRequest,
    request: Request,
    db: DbSession,
    actor: str = Depends(require_moderator),
) -> ModerationResolvedView:
    """Resolve or dismiss one report, optionally banning the reported session."""
    _require_csrf(request)
    return await ModerationService(get_redis()).resolve(
        db,
        report_id,
        action=payload.action,
        note=payload.note,
        ban=payload.ban,
        actor=actor,
    )


@router.get(
    "/api/reports/{report_id}/actions",
    response_model=list[ModerationActionView],
)
async def report_actions(
    report_id: uuid.UUID,
    db: DbSession,
    _: str = Depends(require_moderator),
) -> list[ModerationActionView]:
    if await ModerationRepository(db).get_report(report_id) is None:
        raise not_found("That report could not be found.")
    actions = await ModerationService(get_redis()).actions(db, report_id)
    return [
        ModerationActionView(
            id=action.id,
            created_at=action.created_at,
            actor=action.actor,
            action=action.action,
            report_id=action.report_id,
            subject_session_id=action.subject_session_id,
            note=action.note,
        )
        for action in actions
    ]


_PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chatter moderation</title>
<style>
:root{color-scheme:dark}body{margin:0;background:#131318;color:#ece9f1;font:15px/1.5 system-ui,sans-serif}
header{display:flex;gap:16px;align-items:baseline;padding:18px 24px;border-bottom:1px solid #2c2b34}
h1{font-size:20px;margin:0}main{padding:24px;max-width:1100px;margin:0 auto}
.bar{display:flex;gap:8px;align-items:center;margin-bottom:18px;flex-wrap:wrap}
button,select,input,textarea{font:inherit;border-radius:8px;border:1px solid #3b3946;background:#1c1b22;color:#ece9f1;padding:8px 10px}
button{cursor:pointer}button.primary{background:#f2c46b;color:#1b1408;border-color:#f2c46b;font-weight:600}
.card{background:#1a1920;border:1px solid #302e3a;border-radius:12px;padding:16px;margin-bottom:14px}
.meta{display:flex;gap:12px;flex-wrap:wrap;color:#a8a4b8;font-size:13px;margin-bottom:10px}
.tag{background:#282633;border-radius:999px;padding:2px 9px}
.note{background:#221f2a;border-left:3px solid #6f6687;padding:8px 10px;border-radius:6px;margin:8px 0}
details{margin-top:10px}summary{cursor:pointer;color:#b9b4ca}
table{width:100%;border-collapse:collapse;margin-top:8px;font-size:13px}
td,th{text-align:left;padding:5px 8px;border-bottom:1px solid #2a2833;vertical-align:top}
pre{white-space:pre-wrap;word-break:break-word;margin:0;font:13px/1.45 ui-monospace,monospace}
form{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.muted{color:#8f8a9f}.error{color:#ff9b9b}.empty{padding:40px;text-align:center;color:#8f8a9f}
</style>
</head>
<body>
<header><h1>Chatter moderation</h1><span class="muted">Human review only. Every action is logged.</span></header>
<main>
<div class="bar">
  <label>Status <select id="status">
    <option value="open">Open</option><option value="reviewed">Reviewed</option>
    <option value="dismissed">Dismissed</option><option value="all">All</option>
  </select></label>
  <button id="refresh">Refresh</button>
  <span id="count" class="muted"></span>
  <span id="message" role="status"></span>
</div>
<div id="reports"></div>
</main>
<script src="/internal/moderation/app.js"></script>
</body>
</html>
"""


_SCRIPT = r"""
const BASE = "/internal/moderation";
const state = { status: "open" };
const reportsEl = document.getElementById("reports");
const countEl = document.getElementById("count");
const messageEl = document.getElementById("message");

function csrfToken() {
  const match = document.cookie.match(/(?:^|;\s*)chatter_mod_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}

function meta(label, value) {
  return el("span", label + ": " + (value || "—"), "muted");
}

async function resolve(report, action, ban, note) {
  const response = await fetch(BASE + "/api/reports/" + report.id + "/resolve", {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-moderation-csrf": csrfToken(),
    },
    body: JSON.stringify({ action, ban, note: note || null }),
  });
  if (!response.ok) {
    let detail = response.status + " " + response.statusText;
    try { detail = (await response.json()).error.message; } catch (e) {}
    throw new Error(detail);
  }
  messageEl.textContent = "Saved " + report.id.slice(0, 8) + ".";
  await load();
}

function actionForm(report) {
  const form = el("form");
  const select = el("select");
  for (const [value, label] of [["reviewed", "Reviewed"], ["dismissed", "Dismissed"]]) {
    const option = el("option", label);
    option.value = value;
    select.append(option);
  }
  const note = el("input");
  note.placeholder = "Internal note (optional)";
  note.maxLength = 1000;
  const banLabel = el("label", " Ban reported session");
  const ban = el("input");
  ban.type = "checkbox";
  banLabel.prepend(ban);
  const submit = el("button", "Save decision", "primary");
  submit.type = "submit";
  form.append(select, note, banLabel, submit);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (ban.checked && !confirm("Ban this session and end any active chat?")) return;
    submit.disabled = true;
    try {
      await resolve(report, select.value, ban.checked, note.value.trim());
    } catch (error) {
      messageEl.textContent = error.message;
      messageEl.className = "error";
    } finally {
      submit.disabled = false;
    }
  });
  return form;
}

function evidenceTable(evidence) {
  const messages = (evidence && evidence.messages) || [];
  const details = el("details");
  details.append(el("summary", "Evidence snapshot (" + messages.length + " messages)"));
  const table = el("table");
  const head = el("tr");
  for (const label of ["#", "Sender", "Message", "At"]) head.append(el("th", label));
  table.append(head);
  for (const message of messages) {
    const row = el("tr");
    row.append(el("td", message.seq));
    row.append(el("td", message.sender_session_id === (evidence && evidence.reporter_session_id) ? "reporter" : "reported"));
    const bodyCell = el("td");
    bodyCell.append(el("pre", message.body));
    row.append(bodyCell);
    row.append(el("td", message.created_at));
    table.append(row);
  }
  details.append(table);
  return details;
}

function renderReport(report) {
  const card = el("section", undefined, "card");
  const head = el("div", undefined, "meta");
  head.append(el("span", report.category, "tag"));
  head.append(el("span", report.status, "tag"));
  head.append(meta("report", report.id.slice(0, 8)));
  head.append(meta("when", report.created_at));
  if (report.blocked_partner) head.append(el("span", "reporter blocked", "tag"));
  card.append(head);
  card.append(el("strong", (report.reporter_name || "unknown") + " reported " + (report.reported_name || "unknown")));
  const ids = el("div", undefined, "meta");
  ids.append(meta("reporter id", report.reporter_session_id));
  ids.append(meta("reported id", report.reported_session_id));
  ids.append(meta("match", report.match_id));
  card.append(ids);
  if (report.note) card.append(el("div", report.note, "note"));
  if (report.evidence) card.append(evidenceTable(report.evidence));
  if (report.status === "open") card.append(actionForm(report));
  return card;
}

async function load() {
  messageEl.textContent = "";
  messageEl.className = "";
  reportsEl.replaceChildren(el("p", "Loading…", "empty"));
  const response = await fetch(BASE + "/api/reports?status=" + encodeURIComponent(state.status) + "&limit=100");
  if (!response.ok) {
    reportsEl.replaceChildren(el("p", "Could not load the queue: " + response.status, "empty error"));
    return;
  }
  const data = await response.json();
  countEl.textContent = data.open_count + " open";
  reportsEl.replaceChildren();
  if (!data.reports.length) {
    reportsEl.append(el("p", "Nothing here.", "empty"));
    return;
  }
  for (const report of data.reports) reportsEl.append(renderReport(report));
}

document.getElementById("refresh").addEventListener("click", load);
document.getElementById("status").addEventListener("change", (event) => {
  state.status = event.target.value;
  load();
});
load();
"""
