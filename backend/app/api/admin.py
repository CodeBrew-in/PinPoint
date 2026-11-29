"""Admin area: statistics, people, reports and the audit log. Every route needs an admin (403 for everyone else).

Every change is written to the audit log (services/removal.audit), so admin actions are accountable too.
"""
import csv
import io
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
from app.api.reports import resolve_open_report
from app.services import metrics, sitesettings
from app.services.removal import audit, delete_files, remove_account, remove_location, remove_map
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
        "public": count(db.query(func.count(Map.id)).filter(Map.visibility == "public", Map.hidden_at.is_(None))),
        "private": count(db.query(func.count(Map.id)).filter(Map.visibility != "public", Map.hidden_at.is_(None))),
        "hidden": count(db.query(func.count(Map.id)).filter(Map.hidden_at.isnot(None))),
    }
    content = {
        "places": count(db.query(func.count(Location.id))),
        "hidden_places": count(db.query(func.count(Location.id)).filter(Location.hidden_at.isnot(None))),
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


# ---------- maps and places ----------


class HideBody(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=200)


def _reason(body: HideBody) -> str:
    return (body.reason or "").strip()


def _get_map(db: Session, map_id: int) -> Map:
    map_ = db.get(Map, map_id)
    if map_ is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Map not found")
    return map_


def _get_place(db: Session, place_id: int) -> Location:
    place = db.get(Location, place_id)
    if place is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Place not found")
    return place


def _map_row(map_: Map) -> dict:
    return {
        "id": map_.id,
        "title": map_.title,
        "category": map_.category,
        "visibility": map_.visibility,
        "owner_id": map_.owner_id,
        "owner_username": username_of(map_.owner),
        "places": len(map_.locations),
        "hidden": map_.hidden_at is not None,
        "created_at": _iso(map_.created_at),
        "updated_at": _iso(map_.updated_at),
    }


def _place_row(place: Location) -> dict:
    return {
        "id": place.id,
        "name": place.name,
        "map_id": place.map_id,
        "map_title": place.map.title if place.map else None,
        "owner_id": place.owner_id,
        "owner_username": username_of(place.owner),
        "visibility": place.visibility,
        "hidden": place.hidden_at is not None,
        "map_hidden": place.map is not None and place.map.hidden_at is not None,
        "lat": place.lat,
        "lng": place.lng,
        "tags": list(place.tags or []),
        "photos": len(place.photos),
        "created_at": _iso(place.created_at),
    }


@router.get("/maps")
def list_maps(
    search: str = Query("", max_length=60),
    visibility: Optional[Literal["public", "private"]] = None,
    hidden: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=MAX_PAGE),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
):
    query = db.query(Map)
    term = search.strip()
    if term:
        pattern = _like(term)
        query = query.filter(
            or_(Map.title.ilike(pattern, escape="\\"), Map.description.ilike(pattern, escape="\\"), Map.category.ilike(pattern, escape="\\"))
        )
    if visibility:
        query = query.filter(Map.visibility == visibility)
    if hidden is not None:
        query = query.filter(Map.hidden_at.isnot(None) if hidden else Map.hidden_at.is_(None))
    total = query.count()
    rows = query.order_by(Map.updated_at.desc(), Map.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [_map_row(m) for m in rows]}


@router.post("/maps/{map_id}/hide")
def hide_map(map_id: int, body: HideBody = HideBody(), db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    map_ = _get_map(db, map_id)
    map_.hidden_at = map_.hidden_at or datetime.utcnow()
    audit(db, admin, "map_hidden", "map", map_.id, _reason(body) or map_.title)
    db.commit()
    return _map_row(map_)


@router.post("/maps/{map_id}/unhide")
def unhide_map(map_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    map_ = _get_map(db, map_id)
    map_.hidden_at = None
    audit(db, admin, "map_unhidden", "map", map_.id, map_.title)
    db.commit()
    return _map_row(map_)


@router.delete("/maps/{map_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_map(map_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    """Remove a map, public or private, with every place and photo on it."""
    map_ = _get_map(db, map_id)
    audit(db, admin, "map_removed_by_admin", "map", map_.id, map_.title)
    files = remove_map(db, map_, admin)
    db.commit()
    delete_files(files)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/places")
def list_places(
    search: str = Query("", max_length=60),
    map_id: Optional[int] = None,
    hidden: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=MAX_PAGE),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(admin_user),
):
    query = db.query(Location)
    term = search.strip()
    if term:
        pattern = _like(term)
        query = query.filter(or_(Location.name.ilike(pattern, escape="\\"), Location.description.ilike(pattern, escape="\\")))
    if map_id is not None:
        query = query.filter(Location.map_id == map_id)
    if hidden is not None:
        query = query.filter(Location.hidden_at.isnot(None) if hidden else Location.hidden_at.is_(None))
    total = query.count()
    rows = query.order_by(Location.created_at.desc(), Location.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [_place_row(p) for p in rows]}


@router.post("/places/{place_id}/hide")
def hide_place(place_id: int, body: HideBody = HideBody(), db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    place = _get_place(db, place_id)
    place.hidden_at = place.hidden_at or datetime.utcnow()
    audit(db, admin, "place_hidden", "place", place.id, _reason(body) or place.name)
    db.commit()
    return _place_row(place)


@router.post("/places/{place_id}/unhide")
def unhide_place(place_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    place = _get_place(db, place_id)
    place.hidden_at = None
    audit(db, admin, "place_unhidden", "place", place.id, place.name)
    db.commit()
    return _place_row(place)


@router.delete("/places/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_place(place_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    place = _get_place(db, place_id)
    audit(db, admin, "place_removed_by_admin", "place", place.id, place.name)
    files = remove_location(db, place, admin)
    db.commit()
    delete_files(files)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/places/{place_id}/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_place_photo(place_id: int, photo_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    place = _get_place(db, place_id)
    photo = next((p for p in place.photos if p.id == photo_id), None)
    if photo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    audit(db, admin, "photo_removed_by_admin", "photo", photo.id, f"from place {place.id}")
    filename = photo.filename
    place.photos.remove(photo)
    db.commit()
    delete_files([filename] if filename else [])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- bulk actions (at most 100 at a time, one audit row per item) ----------

MAX_BULK = 100


class ReportsBulk(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_BULK)
    action: Literal["dismiss", "remove"]


class PlacesBulk(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_BULK)
    action: Literal["hide", "unhide", "delete"]


@router.post("/reports/bulk")
def bulk_reports(body: ReportsBulk, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    """Dismiss, or remove the place of, many open reports at once. Reports that are missing or already resolved are skipped."""
    done, files = 0, []
    unique = list(dict.fromkeys(body.ids))
    for report_id in unique:
        report = db.query(Report).filter(Report.id == report_id).with_for_update().first()
        if report is None or report.status != "open":
            continue
        files += resolve_open_report(db, report, admin, body.action)
        done += 1
    db.commit()
    delete_files(files)
    return {"done": done, "skipped": len(unique) - done}


@router.post("/places/bulk")
def bulk_places(body: PlacesBulk, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    """Hide, unhide or delete many places at once. Missing places are skipped."""
    done, files = 0, []
    unique = list(dict.fromkeys(body.ids))
    for place_id in unique:
        place = db.get(Location, place_id)
        if place is None:
            continue
        if body.action == "hide":
            place.hidden_at = place.hidden_at or datetime.utcnow()
            audit(db, admin, "place_hidden", "place", place.id, place.name)
        elif body.action == "unhide":
            place.hidden_at = None
            audit(db, admin, "place_unhidden", "place", place.id, place.name)
        else:
            audit(db, admin, "place_removed_by_admin", "place", place.id, place.name)
            files += remove_location(db, place, admin)
        done += 1
    db.commit()
    delete_files(files)
    return {"done": done, "skipped": len(unique) - done}


# ---------- site settings ----------


class SettingsBody(BaseModel):
    banner_text: Optional[str] = Field(default=None, max_length=280)
    banner_level: Optional[Literal["info", "warning"]] = None
    signups: Optional[Literal["open", "closed", "default"]] = None


def _settings_out(db: Session) -> dict:
    from app.core.settings import signups_open as by_environment

    stored = sitesettings.get(db, "signups_open")
    return {
        **sitesettings.banner(db),
        "signups": stored if stored in ("open", "closed") else "default",
        "signups_open": sitesettings.signups_open(db),
        "signups_default_open": by_environment(),
    }


@router.get("/settings")
def get_settings(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    return _settings_out(db)


@router.put("/settings")
def put_settings(body: SettingsBody, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    """Change only the fields that are sent. An empty banner_text removes the banner; signups "default" goes back to SIGNUPS."""
    changed = []
    if body.banner_text is not None:
        sitesettings.put(db, "banner_text", body.banner_text.strip())
        changed.append("banner_text")
    if body.banner_level is not None:
        sitesettings.put(db, "banner_level", body.banner_level)
        changed.append("banner_level")
    if body.signups is not None:
        sitesettings.put(db, "signups_open", None if body.signups == "default" else body.signups)
        changed.append(f"signups={body.signups}")
    if changed:
        audit(db, admin, "settings_changed", "settings", None, ", ".join(changed))
    db.commit()
    return _settings_out(db)


# ---------- CSV export ----------

MAX_EXPORT_ROWS = 20000


def _safe_cell(value) -> str:
    """Spreadsheets run a cell that starts with = + - @ as a formula; a leading ' makes it plain text."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _csv_response(kind: str, header: list[str], rows) -> Response:
    out = io.StringIO()
    out.write("﻿")  # so Excel reads the letters correctly
    writer = csv.writer(out)
    writer.writerow(header)
    for row in rows:
        writer.writerow([_safe_cell(cell) for cell in row])
    name = f"pinpoint-{kind}-{datetime.utcnow().date().isoformat()}.csv"
    return Response(
        content=out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/export/{kind}.csv")
def export_csv(kind: Literal["users", "places", "reports", "audit"], db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    """A spreadsheet of one list. Never includes password hashes, tokens or anything else secret."""
    if kind == "users":
        users = db.query(User).order_by(User.id).limit(MAX_EXPORT_ROWS).all()
        maps_n, places_n = _counts(db, [u.id for u in users])
        header = ["id", "email", "username", "name", "role", "email_confirmed", "suspended", "suspended_reason", "created_at", "maps", "places"]
        rows = [
            [u.id, u.email, username_of(u), u.name or "", role_name(u), u.email_verified_at is not None, u.suspended_at is not None,
             u.suspended_reason or "", _iso(u.created_at), maps_n.get(u.id, 0), places_n.get(u.id, 0)]
            for u in users
        ]
    elif kind == "places":
        places = db.query(Location).order_by(Location.id).limit(MAX_EXPORT_ROWS).all()
        header = ["id", "name", "map_id", "map_title", "owner", "visibility", "hidden", "lat", "lng", "tags", "photos", "created_at"]
        rows = [
            [p.id, p.name, p.map_id or "", p.map.title if p.map else "", username_of(p.owner), p.visibility, p.hidden_at is not None,
             p.lat, p.lng, "; ".join(p.tags or []), len(p.photos), _iso(p.created_at)]
            for p in places
        ]
    elif kind == "reports":
        reports = db.query(Report).order_by(Report.id).limit(MAX_EXPORT_ROWS).all()
        header = ["id", "place_name", "map_title", "kind", "note", "status", "reporter", "created_at"]
        rows = [[r.id, r.place_name, r.map_title or "", r.kind, r.note, r.status, username_of(r.reporter), _iso(r.created_at)] for r in reports]
    else:
        events = db.query(AuditEvent, User).outerjoin(User, AuditEvent.actor_id == User.id).order_by(AuditEvent.id).limit(MAX_EXPORT_ROWS).all()
        header = ["id", "created_at", "actor", "action", "target_type", "target_id", "detail"]
        rows = [[e.id, _iso(e.created_at), username_of(a) if a else "", e.action, e.target_type, e.target_id or "", e.detail] for e, a in events]
    audit(db, admin, "export_downloaded", "export", None, f"{kind}: {len(rows)} rows")
    db.commit()
    return _csv_response(kind, header, rows)
