"""Settings an admin can change without a redeploy. A stored value wins over the environment variable."""
from typing import Optional

from sqlalchemy.orm import Session

from app.core.settings import signups_open as signups_open_by_environment
from app.models.sitesetting import SiteSetting

BANNER_LEVELS = ("info", "warning")


def get(db: Session, key: str) -> Optional[str]:
    row = db.get(SiteSetting, key)
    return row.value if row else None


def put(db: Session, key: str, value: Optional[str]) -> None:
    """Store a value; None or an empty string removes it (the default applies again)."""
    row = db.get(SiteSetting, key)
    if value is None or value == "":
        if row is not None:
            db.delete(row)
        return
    if row is None:
        db.add(SiteSetting(key=key, value=value))
    else:
        row.value = value


def signups_open(db: Session) -> bool:
    """The admin's switch when it has been set, else SIGNUPS from the environment."""
    stored = get(db, "signups_open")
    if stored in ("open", "closed"):
        return stored == "open"
    return signups_open_by_environment()


def banner(db: Session) -> dict:
    text = get(db, "banner_text") or ""
    level = get(db, "banner_level")
    return {"banner_text": text, "banner_level": level if level in BANNER_LEVELS else "info"}
