"""Recompute deterministic claims/edges after updating extraction code."""

from sqlalchemy import select
from app.config import get_settings
from app.database import make_engine, session_factory
from app.models import GraphOutbox, Project
from app.services.extraction import extract_project

if __name__ == "__main__":
    with session_factory(make_engine(get_settings().database_url))() as db:
        for pid in db.scalars(select(Project.id)):
            extract_project(db, pid)
        for row in db.scalars(select(GraphOutbox)):
            row.status = "PENDING"
            row.generation += 1
        db.commit()
    print("Reprocessed claims and queued graph reconciliation; original records were preserved.")
