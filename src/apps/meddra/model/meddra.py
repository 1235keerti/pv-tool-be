from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin


class MeddraTermModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for MedDRA terms."""

    __tablename__ = "meddra_terms"

    llt_code: Mapped[str] = mapped_column(String(128))
    pt_code: Mapped[str] = mapped_column(String(128))
    primary_soc_code: Mapped[str] = mapped_column(String(128))
    meddra_version: Mapped[str] = mapped_column(String(128))
