"""Admin area: statistics, people, reports and the audit log. Every route needs an admin (403 for everyone else).

Every change is written to the audit log (services/removal.audit), so admin actions are accountable too.
"""
from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Date, cast, func, or_
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.core.roles import has_admin_role, is_listed, role_name
from app.db.database import get_db
from app.models.audit import AuditEvent
from app.models.location import Location, LocationNote, Photo, Report
from app.models.map import Map
from app.models.user import User
from app.schemas.user import username_of
from app.services import metrics
from app.services.removal import audit, delete_files, remove_account
from app.services.serializers import report_out

router = APIRouter(prefix="/admin", tags=["admin"])

MAX_PAGE = 200


def _iso(value: Optional[datetime]) -> Optional[str]:
    """Times are stored as UTC without a zone; the website wants the Z."""
    return value.isoformat() + "Z" if value else None


def _like(text: str) -> str:
    """A LIKE pattern for 'contains text', with the wildcard characters in the text made harmless."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# ---------- statistics ----------


@router.get("/stats")
def stats(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    now = datetime.utcnow()
    week, month = now - timedelta(days=7), now - timedelta(days=30)

    def count(query) -> int:
        return query.scalar() or 0

    users = {
        "total": count(db.query(func.count(User.id))),
        "confirmed": count(db.query(func.count(User.id)).filter(User.email_verified_at.isnot(None))),
        "new_7_days": count(db.query(func.count(User.id)).filter(User.created_at >= week)),
        "new_30_days": count(db.query(func.count(User.id)).filter(User.created_at >= month)),
        "suspended": count(db.query(func.count(User.id)).filter(User.suspended_at.isnot(None))),
    }
    maps = {
        "total": count(db.query(func.count(Map.id))),
        "public": count(db.query(func.count(Map.id)).filter(Map.visibility == "public")),
        "private": count(db.query(func.count(Map.id)).filter(Map.visibility != "public")),
    }
    content = {
        "places": count(db.query(func.count(Location.id))),
        "photos": count(db.query(func.count(Photo.id))),
        "notes": count(db.query(func.count(LocationNote.id))),
        "photo_bytes": count(db.query(func.coalesce(func.sum(Photo.size_bytes), 0))),
    }
    reports = {
        "open": count(db.query(func.count(Report.id)).filter(Report.status == "open")),
        "resolved": count(db.query(func.count(Report.id)).filter(Report.status != "open")),
    }

    per_day = {
        day: n
        for day, n in db.query(cast(User.created_at, Date), func.count(User.id))
        .filter(User.created_at >= month)
        .group_by(cast(User.created_at, Date))
        .all()
    }
    first = (now - timedelta(days=29)).date()
    signups = [
        {"day": (first + timedelta(days=i)).isoformat(), "count": per_day.get(first + timedelta(days=i), 0)} for i in range(30)
    ]

    server = metrics.history(db, days=30)
    today = server[-1]
    total_requests = sum(d["requests"] for d in server)
    total_errors = sum(d["errors_5xx"] for d in server)
    return {
        "generated_at": _iso(now),
        "users": users,
        "maps": maps,
        "content": content,
        "reports": reports,
        "signups_per_day": signups,
        "server": {
            "today": today,
            "last_30_days": {
                "requests": total_requests,
                "server_errors": total_errors,
                "error_rate_percent": round(100 * total_errors / total_requests, 2) if total_requests else 0,
                "average_ms": round(sum(d["average_ms"] * d["requests"] for d in server) / total_requests) if total_requests else 0,
            },
            "per_day": server,
        },
    }


# ---------- users ----------


def _user_row(user: User, maps_n: int = 0, places_n: int = 0) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "username": username_of(user),
        "name": user.name or username_of(user),
        "role": role_name(user),
        "stored_role": user.role or "user",
        "listed_in_settings": is_listed(user.email),
        "email_verified": user.email_verified_at is not None,
        "suspended": user.suspended_at is not None,
        "suspended_reason": user.suspended_reason,
        "created_at": _iso(user.created_at),
        "maps": maps_n,
        "places": places_n,
    }


def _counts(db: Session, ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
    if not ids:
        return {}, {}
    maps_n = dict(db.query(Map.owner_id, func.count(Map.id)).filter(Map.owner_id.in_(ids)).group_by(Map.owner_id).all())
    places_n = dict(
        db.query(Location.owner_id, func.count(Location.id)).filter(Location.owner_id.in_(ids)).group_by(Location.owner_id).all()
    )
    return maps_n, places_n


@router.get("/users")
def list_users(
    search: str = Query("", max_length=60),
    role: Optional[Literal["admin", "moderator", "member", "suspended"]] = None,
    limit: int = Query(50, ge=1, le=MAX_PAGE),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
):
    query = db.query(User)
    term = search.strip()
    if term:
        pattern = _like(term)
        query = query.filter(
            or_(User.email.ilike(pattern, escape="\\"), User.username.ilike(pattern, escape="\\"), User.name.ilike(pattern, escape="\\"))
        )
    if role == "suspended":
        query = query.filter(User.suspended_at.isnot(None))
    total = query.count()
    rows = query.order_by(User.created_at.desc(), User.id.desc()).offset(offset).limit(limit).all()
    if role in ("admin", "moderator", "member"):
        # The effective role depends on the settings lists and on e-mail confirmation, so it is decided here, not in SQL
        rows = [u for u in rows if role_name(u) == role]
    maps_n, places_n = _counts(db, [u.id for u in rows])
    return {"total": total, "items": [_user_row(u, maps_n.get(u.id, 0), places_n.get(u.id, 0)) for u in rows]}


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("/users/{user_id}")
def user_detail(user_id: int, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    user = _get_user(db, user_id)
    maps_n, places_n = _counts(db, [user.id])
    photos_n = db.query(func.count(Photo.id)).filter(Photo.uploaded_by_id == user.id).scalar() or 0
    reports_against = (
        db.query(func.count(Report.id)).join(Location, Report.location_id == Location.id).filter(Location.owner_id == user.id).scalar() or 0
    )
    reports_made = db.query(func.count(Report.id)).filter(Report.reporter_id == user.id).scalar() or 0
    return {
        **_user_row(user, maps_n.get(user.id, 0), places_n.get(user.id, 0)),
        "photos": photos_n,
        "reports_against_their_places": reports_against,
        "reports_made": reports_made,
    }


def _not_self_or_admin(actor: User, target: User, what: str) -> None:
    if target.id == actor.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"You cannot {what} your own account")
    if has_admin_role(target):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"You cannot {what} another admin")


class SuspendBody(BaseModel):
    reason: str = Field(min_length=3, max_length=200)

    @field_validator("reason")
    @classmethod
    def strip(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Please give a reason of at least 3 characters")
        return value


@router.post("/users/{user_id}/suspend")
def suspend_user(user_id: int, body: SuspendBody, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = _get_user(db, user_id)
    _not_self_or_admin(admin, user, "suspend")
    user.suspended_at = datetime.utcnow()
    user.suspended_reason = body.reason
    audit(db, admin, "user_suspended", "user", user.id, body.reason)
    db.commit()
    return _user_row(user)


@router.post("/users/{user_id}/unsuspend")
def unsuspend_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = _get_user(db, user_id)
    user.suspended_at = None
    user.suspended_reason = None
    audit(db, admin, "user_unsuspended", "user", user.id)
    db.commit()
    return _user_row(user)


@router.post("/users/{user_id}/verify-email")
def verify_user_email(user_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = _get_user(db, user_id)
    if user.email_verified_at is None:
        user.email_verified_at = datetime.utcnow()
        audit(db, admin, "email_confirmed_by_admin", "user", user.id)
        db.commit()
    return _user_row(user)


class RoleBody(BaseModel):
    role: Literal["user", "moderator", "admin"]


@router.put("/users/{user_id}/role")
def set_role(user_id: int, body: RoleBody, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    user = _get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot change your own role")
    if is_listed(user.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This address is listed in the server settings (ADMIN_EMAILS or MODERATOR_EMAILS). Change the role there.",
        )
    before = user.role or "user"
    user.role = body.role
    audit(db, admin, "role_changed", "user", user.id, f"{before} to {body.role}")
    db.commit()
    return _user_row(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    """Delete the account and everything it owns (maps, places, photos, notes, reports, shares)."""
    user = _get_user(db, user_id)
    _not_self_or_admin(admin, user, "delete")
    audit(db, admin, "user_deleted_by_admin", "user", user.id, f"{username_of(user)}")
    files = remove_account(db, user, actor=admin)
    db.commit()
    delete_files(files)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- reports ----------


@router.get("/reports")
def all_reports(
    status_filter: Literal["all", "open", "dismissed", "removed"] = Query("all", alias="status"),
    limit: int = Query(100, ge=1, le=MAX_PAGE),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
):
    query = db.query(Report)
    if status_filter != "all":
        query = query.filter(Report.status == status_filter)
    total = query.count()
    rows = query.order_by(Report.created_at.desc(), Report.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [report_out(r).model_dump(mode="json") for r in rows]}


# ---------- audit log ----------


@router.get("/audit")
def audit_log(
    action: str = Query("", max_length=40),
    limit: int = Query(100, ge=1, le=MAX_PAGE),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
):
    query = db.query(AuditEvent, User).outerjoin(User, AuditEvent.actor_id == User.id)
    if action.strip():
        query = query.filter(AuditEvent.action == action.strip())
    total = query.count()
    rows = query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "items": [
            {
                "id": event.id,
                "actor": username_of(actor) if actor else None,
                "action": event.action,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "detail": event.detail,
                "created_at": _iso(event.created_at),
            }
            for event, actor in rows
        ],
    }
