from sqlalchemy import Column, String

from app.db.base import Base


class SiteSetting(Base):
    """Switches an admin can change on the website: the banner text and level, the sign-ups switch."""

    __tablename__ = "site_settings"

    key = Column(String(40), primary_key=True)
    value = Column(String(500), nullable=False, default="")
