from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, String, Text, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin

if TYPE_CHECKING:
    from apps.users.models.user import Users


class AuditSession(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model representing audit sessions for system operations."""
    __tablename__ = "audit_sessions"

    from_user_id: Mapped[str] = mapped_column(String(150), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    to_user_id: Mapped[str | None] = mapped_column(String(150), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    module_name: Mapped[str] = mapped_column(String(120), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(120), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    date_of_operation: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45))

    field_changes: Mapped["AuditFieldChange"] = relationship(
        "AuditFieldChange",
        back_populates="audit_session",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    from_user: Mapped["Users"] = relationship("Users", back_populates="audit_session_from_user", primaryjoin="Users.id == AuditSession.from_user_id")
    to_user: Mapped["Users"] = relationship("Users", back_populates="audit_session_to_user", primaryjoin="Users.id == AuditSession.to_user_id")


class AuditFieldChange(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model representing individual field changes within audit sessions."""
    __tablename__ = "audit_field_changes"

    audit_session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("audit_sessions.id", ondelete="CASCADE"), nullable=False
    )
    meta_data: Mapped[dict] = mapped_column(JSON, nullable=False)

    audit_session: Mapped["AuditSession"] = relationship("AuditSession", back_populates="field_changes")

