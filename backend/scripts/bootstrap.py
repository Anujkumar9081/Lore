from pathlib import Path
from alembic import command
from alembic.config import Config
from app.config import get_settings
from app.database import make_engine, session_factory
from app.demo import seed_demo
from app.services.ingestion import import_workbook


def main():
    settings = get_settings()
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    engine = make_engine(settings.database_url)
    with session_factory(engine)() as db:
        if settings.demo_mode:
            seed_demo(db)
        path = Path(settings.dataset_path)
        if path.is_file():
            job = import_workbook(db, path, settings.dataset_mapping)
            print(f"Participant workbook: {job.counts}")
        else:
            print(
                "Participant workbook not mounted; the fictional payment demo is available if DEMO_MODE=true."
            )
    engine.dispose()


if __name__ == "__main__":
    main()
