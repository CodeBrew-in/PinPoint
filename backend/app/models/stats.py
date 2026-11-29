from sqlalchemy import BigInteger, Column, Date, Integer

from app.db.base import Base


class DailyStat(Base):
    """How busy the server was on one day (written by services/metrics.py)."""

    __tablename__ = "daily_stats"

    day = Column(Date, primary_key=True)
    requests = Column(Integer, nullable=False, default=0)
    errors_4xx = Column(Integer, nullable=False, default=0)
    errors_5xx = Column(Integer, nullable=False, default=0)
    total_ms = Column(BigInteger, nullable=False, default=0)
