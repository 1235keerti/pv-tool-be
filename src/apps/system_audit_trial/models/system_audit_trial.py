from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.clients.models.clients import Clients
from apps.company_product.models.active_substance import ActiveSubstance
from apps.company_product.models.company_product import CompanyProduct
from apps.roles.models.roles import Roles
from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin

if TYPE_CHECKING:
    from apps.users.models.user import Users


class AuditSession(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model representing audit sessions for system operations."""

    __tablename__ = "audit_sessions"

    record_id: Mapped[str | None] = mapped_column(String(150), nullable=True)
    session_record_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    module_name: Mapped[str] = mapped_column(String(120), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(120), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    date_of_operation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(45))

    field_changes: Mapped["AuditFieldChange"] = relationship(
        "AuditFieldChange",
        back_populates="audit_session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    created_by_user: Mapped["Users"] = relationship(
        "Users",
        back_populates="audit_session_created_by_user",
        primaryjoin="Users.id == AuditSession.created_by",
    )

    # --- View-only, module-specific references (no DB FKs) ---
    client_ref: Mapped["Clients | None"] = relationship(
        "Clients",
        primaryjoin="foreign(AuditSession.record_id) == Clients.id",
        viewonly=True,
        uselist=False,
    )

    user_ref: Mapped["Users | None"] = relationship(
        "Users",
        primaryjoin="foreign(AuditSession.record_id) == Users.id",
        viewonly=True,
        uselist=False,
    )

    role_ref: Mapped["Roles | None"] = relationship(
        "Roles",
        primaryjoin="foreign(AuditSession.record_id) == Roles.id",
        viewonly=True,
        uselist=False,
    )

    active_substance_ref: Mapped["ActiveSubstance | None"] = relationship(
        "ActiveSubstance",
        primaryjoin="foreign(AuditSession.record_id) == ActiveSubstance.id",
        viewonly=True,
        uselist=False,
    )

    company_product_ref: Mapped["CompanyProduct | None"] = relationship(
        "CompanyProduct",
        primaryjoin="foreign(AuditSession.record_id) == CompanyProduct.id",
        viewonly=True,
        uselist=False,
    )


class AuditFieldChange(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model representing individual field changes within audit sessions."""

    __tablename__ = "audit_field_changes"

    audit_session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("audit_sessions.id", ondelete="CASCADE"), nullable=False
    )
    meta_data: Mapped[dict] = mapped_column(JSON, nullable=False)

    audit_session: Mapped["AuditSession"] = relationship(
        "AuditSession", back_populates="field_changes"
    )
