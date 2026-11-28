from datetime import timedelta, timezone
from uuid import uuid4
import jwt
from fastapi import HTTPException
from pwdlib import PasswordHash
from sqlalchemy import select
from app.models import Employee, User
from app.timeutils import utcnow

passwords = PasswordHash.recommended()
_dummy_hash = passwords.hash("not-a-real-account-password")


def authenticate(db, username: str, password: str):
    user = db.scalar(select(User).where(User.username == username))
    valid = passwords.verify(password, user.password_hash if user else _dummy_hash)
    if not user or not valid or not user.active:
        raise HTTPException(401, "Invalid credentials")
    if user.employee_id:
        employee = db.get(Employee, user.employee_id)
        if not employee or not employee.active:
            raise HTTPException(401, "Invalid credentials")
    return user


def account_allowed(user, settings):
    if settings.environment == "judge-demo":
        return user.is_demo and user.id == user.username and user.username in {"demo.staff", "demo.admin"}
    return settings.environment != "production" or not user.is_demo


def issue_token(user, settings):
    now = utcnow().replace(tzinfo=timezone.utc)
    return jwt.encode(
        {
            "sub": user.id,
            "iat": now,
            "exp": now + timedelta(minutes=settings.token_minutes),
            "iss": "missing-context",
            "aud": "missing-context-api",
            "jti": str(uuid4()),
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def token_user(db, token: str, settings):
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            audience="missing-context-api",
            issuer="missing-context",
            options={"require": ["sub", "exp", "iat", "jti"]},
        )
        user = db.get(User, claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Invalid or expired credentials") from None
    if not user or not user.active:
        raise HTTPException(401, "Invalid or expired credentials")
    if not account_allowed(user, settings):
        raise HTTPException(401, "Invalid or expired credentials")
    if user.employee_id:
        employee = db.get(Employee, user.employee_id)
        if not employee or not employee.active:
            raise HTTPException(401, "Invalid or expired credentials")
    return user


def require_scope(user, scope):
    if scope not in user.scopes:
        raise HTTPException(403, "Operation not permitted")


def require_admin(user):
    if not user.is_admin or user.is_agent:
        raise HTTPException(403, "Operation not permitted")
