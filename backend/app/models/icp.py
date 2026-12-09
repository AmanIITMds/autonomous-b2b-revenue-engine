from __future__ import annotations

from sqlalchemy import BigInteger, Boolean, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, JSONType
from app.models.mixins import OrgScoped, Timestamps, UUIDPk

DEFAULT_WEIGHTS = {"icp_fit": 30, "buying_intent": 30, "company_growth": 15, "technology": 15, "engagement": 10}


class ICPProfile(UUIDPk, OrgScoped, Timestamps, Base):
    __tablename__ = "icp_profiles"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_icp_name"),)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    target_industries: Mapped[list] = mapped_column(JSONType, default=list)
    company_sizes: Mapped[list] = mapped_column(JSONType, default=list)  # e.g. ["mid-market","enterprise"]
    employee_min: Mapped[int | None] = mapped_column(Integer)
    employee_max: Mapped[int | None] = mapped_column(Integer)
    revenue_min: Mapped[int | None] = mapped_column(BigInteger)
    revenue_max: Mapped[int | None] = mapped_column(BigInteger)
    geographies: Mapped[list] = mapped_column(JSONType, default=list)
    growth_stages: Mapped[list] = mapped_column(JSONType, default=list)
    technologies: Mapped[list] = mapped_column(JSONType, default=list)
    job_openings_keywords: Mapped[list] = mapped_column(JSONType, default=list)
    min_open_roles: Mapped[int | None] = mapped_column(Integer)
    funding_stages: Mapped[list] = mapped_column(JSONType, default=list)
    decision_maker_roles: Mapped[list] = mapped_column(JSONType, default=list)
    exclusions: Mapped[dict] = mapped_column(JSONType, default=dict)  # {industries, countries, domains, keywords}
    scoring_weights: Mapped[dict] = mapped_column(JSONType, default=lambda: dict(DEFAULT_WEIGHTS))
