from collections import defaultdict, deque
from io import BytesIO
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from fastapi import APIRouter, Depends, File, HTTPException, Query as Param, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import Field, SecretStr
from sqlalchemy import func, select, text
from app import models
from app.schemas import (
    AccessUpdate,
    ContextPacket,
    ContextQuery,
    DashboardSummary,
    DecisionEvidence,
    DecisionView,
    EmployeeState,
    EntityReview,
    GraphView,
    Identity,
    OwnershipResult,
    JobView,
    KnowledgeResponse,
    Login,
    Page,
    Query,
    Reassignment,
    RecordBatch,
    TokenResponse,
    StrictModel,
)
from app.security import account_allowed, authenticate, issue_token, require_admin, require_scope, token_user
from app.services.activity import Provider, activity, import_catalog, origin, source_relationship_graph
from app.services.answers import answer_question
from app.services.connections import (
    build_record,
    github_records,
    provider_json,
    slack_authorize_url,
    slack_exchange,
    slack_oauth_configured,
    slack_records,
)
from app.services.context import retrieve_context
from app.services.entity_resolution import normalize
from app.services.evidence import evidence_view
from app.services.graph import drain_outbox, graph_view
from app.services.ingestion import import_records, import_workbook
from app.services.ownership import orphaned, reassign
from app.services.permissions import authorized_sources, is_workbook_source
from app.services.resolver import decision_views, resolve, visible_decisions
from app.timeutils import instant, iso, utcnow

router = APIRouter()
bearer = HTTPBearer(auto_error=False)
_login_attempts, _login_lock = defaultdict(deque), Lock()


def database(request: Request):
    with request.app.state.sessions() as db:
        yield db


def identity(
    request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db=Depends(database)
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return token_user(db, credentials.credentials, request.app.state.settings)


def reader(user=Depends(identity)):
    require_scope(user, "knowledge:read")
    return user


def context_reader(user=Depends(identity)):
    require_scope(user, "context:read")
    return user


def admin(request: Request, user=Depends(identity)):
    require_admin(user)
    if request.app.state.settings.environment == "judge-demo" and request.method not in {"GET", "HEAD"}:
        raise HTTPException(403, "The judge demo is read-only")
    return user


def history_reader(user=Depends(identity)):
    if not ({"knowledge:read", "context:read"} & set(user.scopes)):
        raise HTTPException(403, "Operation not permitted")
    return user


def page(items, offset, limit):
    return Page(items=items[offset : offset + limit], total=len(items), offset=offset, limit=limit)


def job_view(job):
    return JobView(job_id=job.id, status=job.status, counts=job.counts, issues=job.issues)


def decision_bundle(db, user, as_of=None, project_id=None):
    try:
        at = instant(as_of) or utcnow()
    except ValueError:
        raise HTTPException(422, "Use an ISO as_of timestamp") from None
    sources = {s.id: s for s in authorized_sources(db, user, at, project_id)}
    decisions = visible_decisions(db, sources)
    current, verified, views, states, uncertainty = decision_views(db, decisions, sources, at)
    return sources, current, verified, views, states, uncertainty


@router.get("/", tags=["health"])
def root(request: Request):
    index = request.app.state.frontend_dist / "index.html"
    if index.is_file():
        return FileResponse(index, media_type="text/html")
    return {
        "service": "Lore",
        "version": "0.1.0",
        "documentation": "/docs",
        "description": "Evidence-backed organizational memory for employees and configured AI agents.",
    }


@router.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


@router.get("/ready", tags=["health"])
def ready(request: Request, db=Depends(database)):
    try:
        db.execute(text("SELECT 1"))
        enabled = request.app.state.graph.ping()
        pending = db.scalar(
            select(func.count()).select_from(models.GraphOutbox).where(models.GraphOutbox.status != "SYNCED")
        )
        if enabled and pending:
            raise HTTPException(503, "Knowledge graph synchronization is pending")
        return {
            "status": "ready",
            "database": db.bind.dialect.name,
            "graph": "ready" if enabled else "disabled (local development)",
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "A required dependency is unavailable") from None


@router.get("/api/auth/demo", tags=["authentication"])
def demo_mode(request: Request):
    environment = request.app.state.settings.environment
    return {"enabled": environment == "judge-demo", "production": environment == "production"}


@router.post("/api/auth/demo/{role}", response_model=TokenResponse, tags=["authentication"])
def open_demo(role: str, request: Request, db=Depends(database)):
    settings = request.app.state.settings
    if settings.environment != "judge-demo" or role not in {"staff", "admin"}:
        raise HTTPException(404, "Demo role is unavailable")
    user = db.get(models.User, f"demo.{role}")
    if not user or not user.active or not account_allowed(user, settings):
        raise HTTPException(404, "Demo role is unavailable")
    return TokenResponse(access_token=issue_token(user, settings), expires_in=settings.token_minutes * 60)


@router.post("/api/auth/login", response_model=TokenResponse, tags=["authentication"])
def login(body: Login, request: Request, db=Depends(database)):
    settings = request.app.state.settings
    if settings.environment == "judge-demo":
        raise HTTPException(404, "Choose a demo role to open Lore")
    client = request.client.host if request.client else "local"
    now = monotonic()
    with _login_lock:
        if len(_login_attempts) > 10000:
            for key in list(_login_attempts):
                if not _login_attempts[key] or now - _login_attempts[key][-1] > 60:
                    _login_attempts.pop(key, None)
        attempts = _login_attempts[client]
        while attempts and now - attempts[0] > 60:
            attempts.popleft()
        if len(attempts) >= 30:
            raise HTTPException(429, "Too many login attempts; retry later", headers={"Retry-After": "60"})
        attempts.append(now)
    user = authenticate(db, body.username, body.password)
    if not account_allowed(user, settings):
        raise HTTPException(401, "Invalid credentials")
    db.add(models.AuditLog(actor_id=user.id, action="auth.login"))
    db.commit()
    return TokenResponse(access_token=issue_token(user, settings), expires_in=settings.token_minutes * 60)


@router.get("/api/auth/me", response_model=Identity, tags=["authentication"])
def me(user=Depends(identity)):
    return Identity(
        user_id=user.id,
        username=user.username,
        viewer_role=user.viewer_role,
        employee_id=user.employee_id,
        is_admin=user.is_admin,
        is_agent=user.is_agent,
        scopes=user.scopes,
        project_ids=user.project_ids,
    )


@router.post("/api/ingestion/upload", response_model=JobView, tags=["ingestion"])
async def upload(request: Request, file: UploadFile = File(...), user=Depends(admin), db=Depends(database)):
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(422, "Only .xlsx files are supported")
    data = await file.read(request.app.state.settings.upload_limit_bytes + 1)
    await file.close()
    if len(data) > request.app.state.settings.upload_limit_bytes:
        raise HTTPException(413, "Upload exceeds the configured size limit")
    try:
        job = import_workbook(db, BytesIO(data), request.app.state.settings.dataset_mapping)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from None
    db.add(models.AuditLog(actor_id=user.id, action="ingestion.upload", target_id=job.id, details=job.counts))
    db.commit()
    return job_view(job)


@router.post("/api/ingestion/records", response_model=JobView, tags=["ingestion"])
def records(body: RecordBatch, user=Depends(admin), db=Depends(database)):
    job = import_records(db, body.records)
    db.add(
        models.AuditLog(actor_id=user.id, action="ingestion.records", target_id=job.id, details=job.counts)
    )
    db.commit()
    return job_view(job)


class SlackImport(StrictModel):
    project_id: str = Field(min_length=1, max_length=160)
    channel: str = Field(min_length=1, max_length=32)


class GitHubImport(StrictModel):
    project_id: str = Field(min_length=1, max_length=160)
    url: str = Field(min_length=1, max_length=350)
    token: SecretStr = Field(default=SecretStr(""), max_length=500)


def live_entries(entries):
    now = monotonic()
    for key, (expires, _) in list(entries.items()):
        if expires < now:
            del entries[key]
    return entries


def slack_session(request, user_id):
    lock, _, sessions = request.app.state.connections
    with lock:
        entry = live_entries(sessions).get(user_id)
        return entry[1] if entry else None


@router.get("/api/connections/slack", tags=["connections"])
def slack_status(request: Request, user=Depends(admin)):
    settings = request.app.state.settings
    session = slack_session(request, user.id)
    return {
        "oauth_configured": slack_oauth_configured(settings),
        "bot_configured": bool(settings.slack_bot_token.get_secret_value()),
        "workspace": session[1]["name"] if session else None,
    }


@router.post("/api/connections/slack/authorize", tags=["connections"])
def slack_authorize(request: Request, user=Depends(admin)):
    settings = request.app.state.settings
    if not slack_oauth_configured(settings):
        raise HTTPException(422, "Configure the Slack app client ID, secret, and HTTPS callback first.")
    state = token_urlsafe(32)
    lock, flows, _ = request.app.state.connections
    with lock:
        live_entries(flows)
        if len(flows) >= 100:
            raise HTTPException(429, "Too many pending Slack authorizations. Try again shortly.")
        flows[state] = (monotonic() + 600, user.id)
    return {"url": slack_authorize_url(settings, state)}


@router.get("/api/connections/slack/callback", response_class=HTMLResponse, tags=["connections"])
def slack_callback(
    request: Request, state: str = Param(max_length=100), code: str = Param(default="", max_length=300)
):
    lock, flows, sessions = request.app.state.connections
    with lock:
        flow = live_entries(flows).pop(state, None)
    if not flow or not code:
        return HTMLResponse(
            "Slack authorization expired or was cancelled. Return to Lore and try again.",
            status_code=400,
            headers={"Referrer-Policy": "no-referrer"},
        )
    try:
        session = slack_exchange(request.app.state.settings, code)
    except HTTPException:
        return HTMLResponse(
            "Slack authorization failed. Check the Slack app installation settings and try again.",
            status_code=502,
            headers={"Referrer-Policy": "no-referrer"},
        )
    with lock:
        sessions[flow[1]] = (monotonic() + 3600, session)
    return HTMLResponse(
        "Slack is connected for one hour. Close this tab and select Check Slack connection in Lore.",
        headers={"Referrer-Policy": "no-referrer"},
    )


@router.post("/api/connections/slack/disconnect", tags=["connections"])
def slack_disconnect(request: Request, user=Depends(admin)):
    lock, flows, sessions = request.app.state.connections
    with lock:
        sessions.pop(user.id, None)
        for key, (_, user_id) in list(flows.items()):
            if user_id == user.id:
                del flows[key]
    return {"status": "disconnected"}


def connection_import(db, user, project_id, items, provider):
    project = db.get(models.Project, project_id)
    if not project or user.project_ids is not None and project_id not in user.project_ids:
        raise HTTPException(404, "Project not available")
    if not db.scalar(
        select(models.AccessPolicy.id).where(
            models.AccessPolicy.role == user.viewer_role, models.AccessPolicy.visibility == "Restricted"
        )
    ):
        raise HTTPException(403, "This account needs Restricted access to import private source records.")
    try:
        batch = [build_record(project_id, user.id, item) for item in items]
    except (KeyError, TypeError, ValueError, OverflowError):
        raise HTTPException(502, f"{provider} returned a record Lore could not import.") from None
    if db.bind.dialect.name == "postgresql":
        db.execute(select(models.Project.id).where(models.Project.id == project_id).with_for_update())
    now = iso(utcnow())
    for record in batch:
        existing = db.get(models.SourceRecord, record.id)
        record.recorded_at = existing.raw.get("_input", {}).get("recorded_at") if existing else now
    job = import_records(db, batch)
    db.add(
        models.AuditLog(
            actor_id=user.id,
            action=f"connections.{provider.lower()}.import",
            target_id=job.id,
            details=job.counts,
        )
    )
    db.commit()
    return job_view(job)


@router.post("/api/connections/github/import", response_model=JobView, tags=["connections"])
def import_github(body: GitHubImport, user=Depends(admin), db=Depends(database)):
    return connection_import(
        db, user, body.project_id, github_records(body.url, body.token.get_secret_value()), "GitHub"
    )


@router.post("/api/connections/slack/import", response_model=JobView, tags=["connections"])
def import_slack(body: SlackImport, request: Request, user=Depends(admin), db=Depends(database)):
    session = slack_session(request, user.id)
    if session:
        token, team = session
    else:
        token = request.app.state.settings.slack_bot_token.get_secret_value()
        if not token:
            raise HTTPException(422, "Connect Slack or configure the local Slack bot token first.")
        identity = provider_json("Slack", "/auth.test", token=token)
        if not identity.get("bot_id") or not identity.get("team_id"):
            raise HTTPException(422, "Configure a workspace bot token in the backend.")
        team = {"id": identity["team_id"], "name": identity.get("team") or identity["team_id"]}
    return connection_import(
        db, user, body.project_id, slack_records(token, body.channel.strip(), team), "Slack"
    )


@router.get("/api/ingestion/jobs/{job_id}", response_model=JobView, tags=["ingestion"])
def ingestion_job(job_id: str, user=Depends(admin), db=Depends(database)):
    job = db.get(models.IngestionJob, job_id)
    if not job:
        raise HTTPException(404, "Resource not found")
    return job_view(job)


@router.post("/api/ingestion/retry-graph", tags=["ingestion"])
def retry_graph(request: Request, user=Depends(admin), db=Depends(database)):
    return drain_outbox(db, request.app.state.graph)


@router.get("/api/projects", response_model=Page, tags=["knowledge"])
def projects(
    offset: int = Param(0, ge=0),
    limit: int = Param(50, ge=1, le=100),
    workbook_only: bool = False,
    user=Depends(reader),
    db=Depends(database),
):
    ids = {s.project_id for s in authorized_sources(db, user) if not workbook_only or is_workbook_source(s)}
    rows = [
        {"project_id": p.id, "name": p.name}
        for p in db.scalars(
            select(models.Project).where(models.Project.id.in_(ids)).order_by(models.Project.id)
        )
    ]
    return page(rows, offset, limit)


@router.post("/api/knowledge/query", response_model=KnowledgeResponse, tags=["knowledge"])
def knowledge(body: Query, request: Request, user=Depends(reader), db=Depends(database)):
    result = resolve(db, user, body, request.app.state.graph)
    db.add(
        models.AuditLog(
            actor_id=user.id, action="knowledge.query", details={"status": result.resolution_status.value}
        )
    )
    db.commit()
    return result


@router.get("/api/decisions", response_model=Page, tags=["decisions"])
def decisions(
    project_id: str | None = None,
    topic: str | None = None,
    as_of: str | None = None,
    include_history: bool = False,
    offset: int = Param(0, ge=0),
    limit: int = Param(50, ge=1, le=100),
    user=Depends(history_reader),
    db=Depends(database),
):
    _, current, _, views, _, _ = decision_bundle(db, user, as_of, project_id)
    current_ids = {d.id for d in current}
    rows = [
        v.model_dump()
        for v in views.values()
        if (include_history or v.decision_id in current_ids)
        and (not topic or v.topic == topic.lower().strip())
    ]
    return page(sorted(rows, key=lambda r: r["decision_id"]), offset, limit)


@router.get("/api/decisions/{decision_id}", response_model=DecisionView, tags=["decisions"])
def decision(decision_id: str, as_of: str | None = None, user=Depends(history_reader), db=Depends(database)):
    _, _, _, views, _, _ = decision_bundle(db, user, as_of)
    if decision_id not in views:
        raise HTTPException(404, "Resource not found")
    return views[decision_id]


@router.get("/api/decisions/{decision_id}/history", response_model=Page, tags=["decisions"])
def history(
    decision_id: str,
    as_of: str | None = None,
    offset: int = Param(0, ge=0),
    limit: int = Param(50, ge=1, le=100),
    user=Depends(history_reader),
    db=Depends(database),
):
    _, _, _, views, _, _ = decision_bundle(db, user, as_of)
    if decision_id not in views:
        raise HTTPException(404, "Resource not found")
    target = views[decision_id]
    rows = [
        v.model_dump() for v in views.values() if (v.project_id, v.topic) == (target.project_id, target.topic)
    ]
    return page(sorted(rows, key=lambda r: (r["valid_from"] or "", r["decision_id"])), offset, limit)


@router.get("/api/decisions/{decision_id}/evidence", response_model=DecisionEvidence, tags=["decisions"])
def evidence(decision_id: str, as_of: str | None = None, user=Depends(history_reader), db=Depends(database)):
    sources, _, _, views, _, _ = decision_bundle(db, user, as_of)
    if decision_id not in views:
        raise HTTPException(404, "Resource not found")
    return {
        "decision_id": decision_id,
        "evidence": [evidence_view(sources[sid]) for sid in views[decision_id].source_ids],
    }


@router.get("/api/conflicts", response_model=Page, tags=["knowledge"])
def conflicts(
    project_id: str | None = None,
    as_of: str | None = None,
    offset: int = Param(0, ge=0),
    limit: int = Param(50, ge=1, le=100),
    user=Depends(reader),
    db=Depends(database),
):
    from app.services.conflicts import detect_conflicts

    _, current, verified, _, states, _ = decision_bundle(db, user, as_of, project_id)
    return page(detect_conflicts(current, verified, states), offset, limit)


@router.get("/api/graph", response_model=GraphView, tags=["graph"])
def graph(
    request: Request,
    project_id: str | None = None,
    linked_only: bool = False,
    workbook_only: bool = False,
    focus_id: str | None = Param(default=None, max_length=200),
    limit: int = Param(100, ge=1, le=500),
    user=Depends(reader),
    db=Depends(database),
):
    return graph_view(
        db,
        user,
        request.app.state.graph,
        project_id=project_id,
        limit=limit,
        linked_only=linked_only,
        focus_id=focus_id,
        workbook_only=workbook_only,
    )


@router.get("/api/graph/sources", response_model=GraphView, tags=["graph"])
def source_graph(
    project_id: str | None = None,
    focus_id: str | None = Param(default=None, max_length=200),
    limit: int = Param(80, ge=2, le=500),
    user=Depends(reader),
    db=Depends(database),
):
    return source_relationship_graph(db, user, project_id=project_id, focus_id=focus_id, limit=limit)


@router.get("/api/graph/entity/{entity_id}", response_model=GraphView, tags=["graph"])
def entity(
    entity_id: str,
    request: Request,
    depth: int = Param(2, ge=1, le=3),
    limit: int = Param(100, ge=1, le=500),
    project_id: str | None = None,
    workbook_only: bool = False,
    user=Depends(reader),
    db=Depends(database),
):
    result = graph_view(
        db, user, request.app.state.graph, entity_id=entity_id, depth=depth, limit=limit,
        project_id=project_id, workbook_only=workbook_only,
    )
    if not result.nodes:
        raise HTTPException(404, "Resource not found")
    return result


@router.get("/api/projects/{project_id}/graph", response_model=GraphView, tags=["graph"])
def project_graph(
    project_id: str,
    request: Request,
    limit: int = Param(100, ge=1, le=500),
    workbook_only: bool = False,
    user=Depends(reader),
    db=Depends(database),
):
    return graph_view(
        db, user, request.app.state.graph, project_id=project_id, limit=limit, workbook_only=workbook_only
    )


class SourceContext(StrictModel):
    task: str = Field(min_length=2, max_length=4000)
    source: str | None = Field(default=None, max_length=300)


@router.get("/api/activity", tags=["activity"])
def imported_sources(user=Depends(history_reader), db=Depends(database)):
    return {"sources": import_catalog(db, user)}


@router.get("/api/activity/{provider}", tags=["activity"])
def provider_activity(
    provider: Provider,
    source: str | None = Param(default=None, max_length=300),
    user=Depends(history_reader),
    db=Depends(database),
):
    return activity(db, user, provider, source_name=source)


@router.post("/api/activity/{provider}/context", tags=["activity"])
def provider_context(
    provider: Provider, body: SourceContext, user=Depends(context_reader), db=Depends(database)
):
    return activity(db, user, provider, query=body.task, source_name=body.source, limit=8)


@router.post("/api/activity/{provider}/answer", tags=["activity"])
def provider_answer(
    provider: Provider, body: SourceContext, request: Request, user=Depends(reader), db=Depends(database)
):
    return answer_question(db, user, provider, body.source, body.task, request.app.state.settings.local_answer_model)


class AgentSourceAccess(StrictModel):
    provider: Provider
    source: str = Field(min_length=1, max_length=300)
    agent_id: str = Field(min_length=1, max_length=160)
    grant: bool


class StaffSourceAccess(StrictModel):
    provider: Provider
    source: str = Field(min_length=1, max_length=300)
    user_id: str = Field(min_length=1, max_length=160)
    grant: bool


@router.get("/api/source-agents", tags=["activity"])
def source_agents(user=Depends(admin), db=Depends(database)):
    agents = db.scalars(
        select(models.User).where(models.User.is_agent.is_(True), models.User.active.is_(True))
    )
    return {
        "agents": [
            {"id": agent.id, "name": agent.username, "projects": agent.project_ids}
            for agent in agents
            if agent.project_ids and "context:read" in agent.scopes and agent.viewer_role != "External"
        ]
    }


@router.post("/api/source-agents/access", tags=["activity"])
def set_source_agent_access(body: AgentSourceAccess, user=Depends(admin), db=Depends(database)):
    agent = db.get(models.User, body.agent_id)
    if not agent or not agent.is_agent:
        raise HTTPException(404, "Agent account not found")
    if body.grant and (not agent.active or "context:read" not in agent.scopes or not agent.project_ids):
        raise HTTPException(422, "Use an active agent account with a project scope and context access.")
    if body.grant and not db.scalar(
        select(models.AccessPolicy.id).where(
            models.AccessPolicy.role == agent.viewer_role,
            models.AccessPolicy.visibility.in_(["Internal", "Restricted"]),
        )
    ):
        raise HTTPException(422, "The agent’s role does not permit access to imported sources.")
    return update_import_access(db, user, agent, body, "activity.agent_access")


def staff_can_receive_import(db, account):
    return (
        account.active
        and not account.is_agent
        and "knowledge:read" in account.scopes
        and db.scalar(
            select(models.AccessPolicy.id).where(
                models.AccessPolicy.role == account.viewer_role,
                models.AccessPolicy.visibility == "Internal",
            )
        ) is not None
    )


@router.get("/api/source-staff", tags=["activity"])
def source_staff(user=Depends(admin), db=Depends(database)):
    accounts = db.scalars(
        select(models.User)
        .where(models.User.id != user.id, models.User.is_agent.is_(False), models.User.active.is_(True))
        .order_by(models.User.username)
    )
    return {"accounts": [
        {"id": account.id, "name": account.username}
        for account in accounts
        if staff_can_receive_import(db, account)
    ]}


@router.post("/api/source-staff/access", tags=["activity"])
def set_source_staff_access(body: StaffSourceAccess, user=Depends(admin), db=Depends(database)):
    account = db.get(models.User, body.user_id)
    if not account or account.is_agent or account.id == user.id:
        raise HTTPException(404, "Staff account not found")
    if body.grant and not staff_can_receive_import(db, account):
        raise HTTPException(422, "Choose an active account whose role can read internal records.")
    return update_import_access(db, user, account, body, "activity.staff_access")


def update_import_access(db, user, recipient, body, action):
    owned = [
        source
        for source in authorized_sources(db, user)
        if source.id.startswith(body.provider.upper() + "-")
        and source.visibility == "Restricted"
        and origin(source).get("provider") == body.provider
        and origin(source).get("source") == body.source
        and (source.raw.get("_input") or {}).get("allowed_user_ids") == [user.id]
        and source.allowed_user_ids is not None
    ]
    records = [
        source for source in owned
        if not body.grant or recipient.project_ids is None or source.project_id in recipient.project_ids
    ]
    if not records:
        raise HTTPException(422, "No records you imported for this source are available to share with this account.")
    if db.bind.dialect.name == "postgresql":
        records = list(
            db.scalars(
                select(models.SourceRecord)
                .where(models.SourceRecord.id.in_([source.id for source in records]))
                .order_by(models.SourceRecord.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )
    changed = 0
    for source in records:
        if source.allowed_user_ids is None or user.id not in source.allowed_user_ids:
            continue
        acl = set(source.allowed_user_ids)
        updated = acl | {recipient.id} if body.grant else acl - {recipient.id}
        if updated != acl:
            source.allowed_user_ids = sorted(updated)
            changed += 1
    db.add(
        models.AuditLog(
            actor_id=user.id,
            action=action,
            target_id=recipient.id,
            details={
                "provider": body.provider,
                "source": body.source,
                "grant": body.grant,
                "changed": changed,
            },
        )
    )
    db.commit()
    return {"records": len(records), "changed": changed, "grant": body.grant}


@router.post("/api/context/retrieve", response_model=ContextPacket, tags=["agent context"])
def context(body: ContextQuery, request: Request, user=Depends(context_reader), db=Depends(database)):
    return retrieve_context(db, user, body, request.app.state.settings, request.app.state.graph)


@router.get("/api/context/schema", tags=["agent context"])
def context_schema(user=Depends(context_reader)):
    return ContextPacket.model_json_schema()


@router.get("/api/ownership/orphaned", response_model=Page, tags=["ownership"])
def orphaned_ownership(
    offset: int = Param(0, ge=0),
    limit: int = Param(50, ge=1, le=100),
    user=Depends(reader),
    db=Depends(database),
):
    return page(orphaned(db, user), offset, limit)


@router.post("/api/ownership/reassign", response_model=OwnershipResult, tags=["ownership"])
def ownership_reassign(body: Reassignment, user=Depends(admin), db=Depends(database)):
    return reassign(db, user, body)


@router.patch("/api/employees/{employee_id}", tags=["ownership"])
def update_employee(employee_id: str, body: EmployeeState, user=Depends(admin), db=Depends(database)):
    employee = db.get(models.Employee, employee_id)
    if not employee:
        raise HTTPException(404, "Resource not found")
    employee.active = body.active
    db.add(
        models.AuditLog(
            actor_id=user.id,
            action="employee.set_active",
            target_id=employee_id,
            details={"active": body.active},
        )
    )
    db.commit()
    return {"employee_id": employee_id, "active": employee.active}


@router.post("/api/extraction/entity-review", tags=["extraction"])
def review_entity(body: EntityReview, user=Depends(admin), db=Depends(database)):
    if not db.get(models.Project, body.project_id) or not db.get(models.Employee, body.employee_id):
        raise HTTPException(422, "Invalid entity reference")
    db.merge(
        models.EntityCorrection(
            alias=normalize(body.alias), project_id=body.project_id, employee_id=body.employee_id
        )
    )
    affected = []
    for source in db.scalars(
        select(models.SourceRecord).where(models.SourceRecord.project_id == body.project_id)
    ):
        unresolved = source.raw.get("original", {}).get("unresolved_references", {})
        decision = db.scalar(select(models.Decision).where(models.Decision.primary_source_id == source.id))
        for field, reference in unresolved.items():
            if normalize(reference) != normalize(body.alias):
                continue
            if field == "author_id":
                source.author_id = body.employee_id
            elif field == "owner_id" and source.kind == "task":
                db.get(models.Task, source.id).owner_id = body.employee_id
            elif field == "decision.owner_id" and decision:
                decision.owner_id = body.employee_id
            elif field == "decision.approved_by" and decision:
                decision.approved_by = body.employee_id
            affected.append(source.id)
        if source.id in affected:
            outbox = db.get(models.GraphOutbox, source.id)
            if outbox:
                outbox.status = "PENDING"
                outbox.generation += 1
    db.add(
        models.AuditLog(
            actor_id=user.id,
            action="entity.review",
            target_id=body.employee_id,
            details={"project_id": body.project_id, "alias": body.alias},
        )
    )
    db.flush()
    from app.services.extraction import extract_project

    extract_project(db, body.project_id)
    db.commit()
    return {"status": "reviewed", "employee_id": body.employee_id, "source_ids": sorted(set(affected))}


@router.get("/api/extraction/review", response_model=Page, tags=["extraction"])
def extraction_review(
    offset: int = Param(0, ge=0),
    limit: int = Param(50, ge=1, le=100),
    user=Depends(admin),
    db=Depends(database),
):
    sources = {s.id: s for s in authorized_sources(db, user)}
    rows = [
        {
            "source_id": source.id,
            "unresolved_references": source.raw.get("original", {}).get("unresolved_references", {}),
        }
        for source in sources.values()
        if source.raw.get("original", {}).get("unresolved_references")
    ]
    return page(rows, offset, limit)


@router.patch("/api/sources/{source_id}/access", tags=["security"])
def update_source_access(source_id: str, body: AccessUpdate, user=Depends(admin), db=Depends(database)):
    source = db.get(models.SourceRecord, source_id)
    if not source:
        raise HTTPException(404, "Resource not found")
    if body.allowed_user_ids is not None:
        known = set(db.scalars(select(models.User.id).where(models.User.id.in_(body.allowed_user_ids))))
        if known != set(body.allowed_user_ids):
            raise HTTPException(422, "Unknown user reference")
    previous = {"visibility": source.visibility, "allowed_user_ids": source.allowed_user_ids}
    source.visibility, source.allowed_user_ids = body.visibility, body.allowed_user_ids
    db.add(
        models.AuditLog(
            actor_id=user.id,
            action="source.access",
            target_id=source_id,
            details={"previous": previous, "new": body.model_dump()},
        )
    )
    db.commit()
    return {
        "source_id": source_id,
        "visibility": source.visibility,
        "allowed_user_ids": source.allowed_user_ids,
    }


@router.get("/api/dashboard/summary", response_model=DashboardSummary, tags=["dashboard"])
def summary(user=Depends(reader), db=Depends(database)):
    sources, current, verified, _, states, _ = decision_bundle(db, user)
    from app.services.conflicts import detect_conflicts

    conflicts = detect_conflicts(current, verified, states)
    return {
        "accessible_records": len(sources),
        "accessible_projects": len({s.project_id for s in sources.values()}),
        "current_decisions": len(current),
        "unresolved_conflicts": sum(not c["resolved"] for c in conflicts),
        "ownership_gaps": len(orphaned(db, user)),
    }


@router.get("/api/evaluation/results", response_model=Page, tags=["evaluation"])
def evaluation(
    offset: int = Param(0, ge=0),
    limit: int = Param(20, ge=1, le=100),
    user=Depends(admin),
    db=Depends(database),
):
    items = [
        {"id": row.id, "created_at": iso(row.created_at), "metrics": row.metrics}
        for row in db.scalars(
            select(models.EvaluationResult).order_by(models.EvaluationResult.created_at.desc())
        )
    ]
    return page(items, offset, limit)
