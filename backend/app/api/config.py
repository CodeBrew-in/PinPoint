from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.emailconfig import verification_required
from app.db.database import get_db
from app.services import sitesettings

router = APIRouter(tags=["config"])


@router.get("/config")
def public_config(db: Session = Depends(get_db)):
    """Settings the website needs before anyone signs in: whether signup is open, whether e-mail must be
    confirmed, and the banner an admin may have set."""
    return {
        "signups_open": sitesettings.signups_open(db),
        "email_verification": verification_required(),
        **sitesettings.banner(db),
    }
