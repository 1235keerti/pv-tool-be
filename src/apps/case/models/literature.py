from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Date
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin
from core.db import Base

if TYPE_CHECKING:
    from apps.case.models.case import Case


class CaseLiteratureModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for case literature."""

    __tablename__ = "case_literature"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    article_title: Mapped[str | None] = mapped_column(String(512))
    journal_title: Mapped[str | None] = mapped_column(String(255))
    publication_date: Mapped[date | None] = mapped_column(Date)
    edition: Mapped[str | None] = mapped_column(String(64))
    literature_reference: Mapped[str | None] = mapped_column(String(255))
    doi_name: Mapped[str | None] = mapped_column(String(255))
    page_no: Mapped[str | None] = mapped_column(String(32))

    # Relationship
    case: Mapped["Case"] = relationship("Case", back_populates="literatures")
