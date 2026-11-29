from datetime import datetime

from sqlalchemy import Column, DateTime, Index, Integer, String, text

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    # One account per address and per username, whatever the upper/lower case
    __table_args__ = (
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    # Added in contract v2. Older rows have no username: the API falls back to the email name.
    username = Column(String(30), nullable=True, index=True)
    name = Column(String(60), nullable=True)
    bio = Column(String(180), nullable=False, default="", server_default="")
    # Set when the person opened the link e-mailed to this address, proving they own it
    email_verified_at = Column(DateTime, nullable=True)
    # 'user' (default), 'moderator' or 'admin'. Addresses in MODERATOR_EMAILS / ADMIN_EMAILS count as well (core/roles.py).
    role = Column(String(12), nullable=False, default="user", server_default="user")
    # Set by an admin: a suspended person cannot sign in or use the API
    suspended_at = Column(DateTime, nullable=True)
    suspended_reason = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )
