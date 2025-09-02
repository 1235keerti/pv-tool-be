from typing import TYPE_CHECKING, List
from enum import Enum

from sqlalchemy import ForeignKey, String, Text, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin
from core.db import Base

if TYPE_CHECKING:
    from apps.case.models.case import Case
    from apps.master_modules.models.setup import LookupValuesModel

class CaseClinicalStudyModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for case clinical study."""

    __tablename__ = "case_clinical_studies"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    protocol_no: Mapped[str | None] = mapped_column(String(128))
    eudract_no: Mapped[str | None] = mapped_column(String(128))
    study_identification_fda: Mapped[str | None] = mapped_column(String(128))
    study_identification_eudract: Mapped[str | None] = mapped_column(String(128))
    study_type: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id")
    )
    study_description: Mapped[str | None] = mapped_column(Text)
    patient_no: Mapped[str | None] = mapped_column(String(128))
    treatment_arm: Mapped[str | None] = mapped_column(String(128))
    code_broken_id: Mapped[str | None] = mapped_column(ForeignKey("lookup_values_model.id"))
    primary_test_compound: Mapped[str | None] = mapped_column(String(255))
    study_phase: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id")
    )
    other_examination_details: Mapped[str | None] = mapped_column(Text)
    site_no: Mapped[str | None] = mapped_column(String(64))
    randomization_no: Mapped[str | None] = mapped_column(String(64))
    center_no: Mapped[str | None] = mapped_column(String(64))
    study_design: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id")
    )
    blinding_technique: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id")
    )

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="clinical_study")
    study_registrations: Mapped[List["CaseStudyRegistrationModel"]] = relationship(
        "CaseStudyRegistrationModel", 
        back_populates="clinical_study",
        cascade="all, delete-orphan"
    )
    code_broken: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[code_broken_id],
        lazy="joined"
    )
    study_type_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[study_type],
        lazy="joined"
    )
    study_phase_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[study_phase],
        lazy="joined"
    )
    study_design_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[study_design],
        lazy="joined"
    )
    blinding_technique_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[blinding_technique],
        lazy="joined"
    )


class CaseStudyRegistrationModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for case study registration."""

    __tablename__ = "case_study_registrations"

    clinical_study_id: Mapped[str] = mapped_column(ForeignKey("case_clinical_studies.id"))
    registration_number: Mapped[str | None] = mapped_column(String(128))
    country: Mapped[str | None] = mapped_column(ForeignKey("lookup_values_model.id"))

    # Relationships
    clinical_study: Mapped["CaseClinicalStudyModel"] = relationship(
        "CaseClinicalStudyModel", 
        back_populates="study_registrations"
    )
    country_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel",
        foreign_keys=[country],
        lazy="joined"
    )
