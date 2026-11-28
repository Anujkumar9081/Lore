import pytest
from sqlalchemy import event, func, select

from app.database import Base, make_engine
from app.models import Employee, GraphOutbox, SourceRecord
from scripts.migrate_sqlite import copy_records


def test_copy_preserves_records_and_requeues_graph(db):
    target = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(target)
    counts = copy_records(db.bind, target)
    with db.bind.connect() as source, target.connect() as destination:
        assert counts["source_records"] > 0
        for model in (SourceRecord, Employee):
            table = model.__table__
            expected = list(source.execute(select(table).order_by(table.c.id)).mappings())
            actual = list(destination.execute(select(table).order_by(table.c.id)).mappings())
            assert actual == expected
        assert set(destination.execute(select(GraphOutbox.status)).scalars()) == {"PENDING"}
    with pytest.raises(ValueError, match="Destination contains"):
        copy_records(db.bind, target)
    target.dispose()


def test_copy_rolls_back_all_tables_if_an_insert_fails(db):
    target = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(target)

    @event.listens_for(target, "before_cursor_execute")
    def reject_sources(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO source_records"):
            raise RuntimeError("Simulated interrupted copy")

    with pytest.raises(RuntimeError, match="Simulated interrupted"):
        copy_records(db.bind, target)
    with target.connect() as destination:
        assert all(
            destination.scalar(select(func.count()).select_from(table)) == 0
            for table in Base.metadata.sorted_tables
        )
    target.dispose()
