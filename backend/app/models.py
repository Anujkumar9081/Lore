from datetime import datetime
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from pgvector.sqlalchemy import Vector
from app.database import Base
from app.timeutils import utcnow


def uid():
    return str(uuid4())


class Role(Base):
    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)


class AccessPolicy(Base):
    __tablename__ = "access_policies"
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    role: Mapped[str] = mapped_column(ForeignKey("roles.name"), index=True)
    visibility: Mapped[str] = mapped_column(String(80))
    __table_args__ = (UniqueConstraint("role", "visibility"),)


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    team: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(80), default="Contributor")
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(160), primary_key=True, default=uid)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    viewer_role: Mapped[str] = mapped_column(ForeignKey("roles.name"))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_agent: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    scopes: Mapped[list] = mapped_column(JSON, default=lambda: ["knowledge:read"])
    project_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    approval_policy: Mapped[str] = mapped_column(String(40), default="explicit_status")
    authorized_approvers: Mapped[list] = mapped_column(JSON, default=list)


class ProjectMembership(Base):
    __tablename__ = "project_memberships"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(80), default="member")


class SourceRecord(Base):
    __tablename__ = "source_records"
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="UNKNOWN")
    author_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    visibility: Mapped[str] = mapped_column(String(80), index=True)
    allowed_user_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    timestamp: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    raw: Mapped[dict] = mapped_column(JSON)
    checksum: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list | None] = mapped_column(
        JSON().with_variant(Vector(384), "postgresql"), nullable=True
    )


class Document(Base):
    __tablename__ = "documents"
    source_id: Mapped[str] = mapped_column(ForeignKey("source_records.id"), primary_key=True)
    supersedes_source_id: Mapped[str | None] = mapped_column(String(160))


class Message(Base):
    __tablename__ = "messages"
    source_id: Mapped[str] = mapped_column(ForeignKey("source_records.id"), primary_key=True)
    channel: Mapped[str] = mapped_column(String(100), default="")


class Meeting(Base):
    __tablename__ = "meetings"
    source_id: Mapped[str] = mapped_column(ForeignKey("source_records.id"), primary_key=True)
    chair_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))


class Task(Base):
    __tablename__ = "tasks"
    source_id: Mapped[str] = mapped_column(ForeignKey("source_records.id"), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    due_date: Mapped[str | None] = mapped_column(String(30))
    source_doc: Mapped[str | None] = mapped_column(String(160))


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[str] = mapped_column(String(180), primary_key=True)
    primary_source_id: Mapped[str] = mapped_column(ForeignKey("source_records.id"), unique=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    topic: Mapped[str] = mapped_column(String(250), index=True)
    selected_value: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(500))
    rationale: Mapped[str | None] = mapped_column(Text)
    alternatives: Mapped[list] = mapped_column(JSON, default=list)
    constraints: Mapped[list] = mapped_column(JSON, default=list)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    approval_status: Mapped[str] = mapped_column(String(40))
    verification_status: Mapped[str] = mapped_column(String(40), default="EVIDENCE_CHECKED")
    valid_from: Mapped[datetime | None] = mapped_column(DateTime)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime)
    supersedes_decision_id: Mapped[str | None] = mapped_column(String(180))
    revokes_decision_id: Mapped[str | None] = mapped_column(String(180))
    source_ids: Mapped[list] = mapped_column(JSON)
    __table_args__ = (Index("ix_decision_topic_project", "project_id", "topic"),)


class ExtractionResult(Base):
    __tablename__ = "extraction_results"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("source_records.id"), index=True)
    claim: Mapped[dict] = mapped_column(JSON)
    review_status: Mapped[str] = mapped_column(String(40), default="EVIDENCE_CHECKED")


class GraphEdge(Base):
    __tablename__ = "graph_edges"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_node: Mapped[str] = mapped_column(String(200), index=True)
    target_node: Mapped[str] = mapped_column(String(200), index=True)
    relation: Mapped[str] = mapped_column(String(40))
    source_ids: Mapped[list] = mapped_column(JSON)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)


class GraphOutbox(Base):
    __tablename__ = "graph_outbox"
    source_id: Mapped[str] = mapped_column(ForeignKey("source_records.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    generation: Mapped[int] = mapped_column(Integer, default=1)
    error: Mapped[str | None] = mapped_column(String(100))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    id: Mapped[str] = mapped_column(String(160), primary_key=True, default=uid)
    status: Mapped[str] = mapped_column(String(40), default="RUNNING")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    counts: Mapped[dict] = mapped_column(JSON, default=dict)
    issues: Mapped[list] = mapped_column(JSON, default=list)


class ContextRequest(Base):
    __tablename__ = "context_requests"
    id: Mapped[str] = mapped_column(String(160), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resolution_status: Mapped[str] = mapped_column(String(40))
    latency_ms: Mapped[int] = mapped_column(Integer)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(160), primary_key=True, default=uid)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100))
    target_id: Mapped[str | None] = mapped_column(String(200))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    id: Mapped[str] = mapped_column(String(160), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    metrics: Mapped[dict] = mapped_column(JSON)


class EntityCorrection(Base):
    __tablename__ = "entity_corrections"
    alias: Mapped[str] = mapped_column(String(200), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"))
