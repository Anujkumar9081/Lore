import argparse
import getpass
from sqlalchemy import select
from app.config import get_settings
from app.database import make_engine, session_factory
from app.models import Employee, Project, Role, User
from app.security import passwords


def main():
    parser = argparse.ArgumentParser(
        description="Provision a trusted account; passwords are never command-line arguments"
    )
    parser.add_argument("username")
    parser.add_argument("--viewer-role", required=True)
    parser.add_argument("--employee-id")
    parser.add_argument("--admin", action="store_true")
    parser.add_argument("--agent", action="store_true")
    parser.add_argument("--project", action="append", default=None)
    args = parser.parse_args()
    if args.admin and args.agent:
        raise SystemExit("Agents cannot be administrators")
    password = getpass.getpass("New password (12+ characters): ")
    if len(password) < 12 or password != getpass.getpass("Repeat password: "):
        raise SystemExit("Password is too short or did not match")
    with session_factory(make_engine(get_settings().database_url))() as db:
        if db.scalar(select(User).where(User.username == args.username)):
            raise SystemExit("User already exists")
        if not db.get(Role, args.viewer_role):
            raise SystemExit("Import access policies before creating users")
        if args.employee_id and not db.get(Employee, args.employee_id):
            raise SystemExit("Unknown employee")
        if any(not db.get(Project, pid) for pid in (args.project or [])):
            raise SystemExit("Unknown project")
        db.add(
            User(
                username=args.username,
                viewer_role=args.viewer_role,
                employee_id=args.employee_id,
                password_hash=passwords.hash(password),
                is_admin=args.admin,
                is_agent=args.agent,
                project_ids=args.project,
                scopes=["context:read"] if args.agent else ["knowledge:read", "context:read"],
            )
        )
        db.commit()
    print("Account created.")


if __name__ == "__main__":
    main()
