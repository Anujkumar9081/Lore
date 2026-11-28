import argparse
import json
from app.config import get_settings
from app.database import make_engine, session_factory
from app.services.ingestion import import_workbook


def main():
    parser = argparse.ArgumentParser(
        description="Import the official participant workbook, preserving source IDs and ACLs"
    )
    parser.add_argument("workbook")
    parser.add_argument("--mapping", default=get_settings().dataset_mapping)
    args = parser.parse_args()
    with session_factory(make_engine(get_settings().database_url))() as db:
        job = import_workbook(db, args.workbook, args.mapping)
        print(
            json.dumps(
                {"job_id": job.id, "status": job.status, "counts": job.counts, "issues": job.issues}, indent=2
            )
        )


if __name__ == "__main__":
    main()
