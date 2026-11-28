from app.config import get_settings
from app.database import make_engine, session_factory
from app.demo import seed_demo

if __name__ == "__main__":
    settings = get_settings()
    if not settings.demo_mode or settings.environment == "production":
        raise SystemExit("Demo seeding is disabled outside explicit development demo mode")
    with session_factory(make_engine(settings.database_url))() as db:
        print(seed_demo(db).counts)
