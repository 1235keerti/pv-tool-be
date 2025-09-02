"""Laboratory model module."""

from typing import TYPE_CHECKING, List

from sqlalchemy import ForeignKey, String, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin

if TYPE_CHECKING:
    from apps.case.models.case import Case
    from apps.master_modules.models.setup import LookupValuesModel


class LaboratoryModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for laboratory test results."""

    __tablename__ = "laboratory"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    test_date: Mapped[str | None] = mapped_column(String(64))
    test_name: Mapped[str | None] = mapped_column(String(255))
    test_result: Mapped[str | None] = mapped_column(String(255))
    test_result_unit: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_laboratory_test_result_unit")
    )
    test_result_unit_text: Mapped[str | None] = mapped_column(String(64))
    normal_value_high: Mapped[str | None] = mapped_column(String(64))
    normal_value_low: Mapped[str | None] = mapped_column(String(64))

    test_result_code: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_laboratory_test_result_code")
    )
    result_unstructured_data: Mapped[str | None] = mapped_column(Text)
    more_info: Mapped[bool] = mapped_column(Boolean, default=False)
    comments: Mapped[str | None] = mapped_column(Text)

    # MedDRA fields
    llt_code: Mapped[str | None] = mapped_column(String(8))
    llt_description: Mapped[str | None] = mapped_column(String(256))
    pt_code: Mapped[str | None] = mapped_column(String(8))
    pt_description: Mapped[str | None] = mapped_column(String(256))
    primary_soc_code: Mapped[str | None] = mapped_column(String(8))
    primary_soc_description: Mapped[str | None] = mapped_column(String(256))
    meddra_version: Mapped[str | None] = mapped_column(String(10))

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="laboratory_tests")
    test_result_unit_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[test_result_unit],
        lazy="joined"
    )
    test_result_code_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[test_result_code],
        lazy="joined"
    )

    def __repr__(self) -> str:
        """String representation of the laboratory test."""
        return f"<LaboratoryTest(id={self.id}, test_name={self.test_name})>"
