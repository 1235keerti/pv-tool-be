"""Case models module."""

from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import JSON, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.case.types.component_types import ComponentType
from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin

if TYPE_CHECKING:
    from apps.case.models import ReporterInfoModel
    from apps.case.models.clinical_study import CaseClinicalStudyModel
    from apps.case.models.laboratory import LaboratoryModel
    from apps.case.models.literature import CaseLiteratureModel
    from apps.clients.models.clients import Clients
    from apps.master_modules.models.setup import LookupValuesModel


class CaseNumberConfiguration(Base, ULIDPrimaryKeyMixin, TimeStampMixin):
    """Configuration for case number generation patterns."""

    __tablename__ = "case_number_configurations"
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    separator: Mapped[str] = mapped_column(String(10), default="-")
    is_active: Mapped[bool] = mapped_column(default=True)
    meta_data: Mapped[dict | None] = mapped_column(JSON)

    # Relationships
    components: Mapped[List["CaseNumberComponent"]] = relationship(
        "CaseNumberComponent", back_populates="config", cascade="all, delete-orphan"
    )
    sequence_trackers: Mapped[List["CaseSequenceTracker"]] = relationship(
        "CaseSequenceTracker", back_populates="config", cascade="all, delete-orphan"
    )
    cases: Mapped[List["Case"]] = relationship(
        "Case", back_populates="config", cascade="all, delete-orphan"
    )
    client: Mapped["Clients"] = relationship(
        "Clients", back_populates="case_number_configurations"
    )

    def __repr__(self) -> str:
        """String representation of the case number configuration."""
        return f"<CaseNumberConfiguration(id={self.id}, name={self.name})>"


class CaseNumberComponent(Base, ULIDPrimaryKeyMixin, TimeStampMixin):
    """Individual components that make up a case number pattern."""

    __tablename__ = "case_number_components"

    config_id: Mapped[str] = mapped_column(
        ForeignKey("case_number_configurations.id"), nullable=False
    )
    component_type: Mapped[ComponentType] = mapped_column(Integer, nullable=False)
    size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    prompt: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ordering: Mapped[int] = mapped_column(Integer, nullable=False)

    # Relationships
    config: Mapped["CaseNumberConfiguration"] = relationship(
        "CaseNumberConfiguration", back_populates="components"
    )

    def __repr__(self) -> str:
        """String representation of the case number component."""
        return f"<CaseNumberComponent(id={self.id}, type={ComponentType.get_display_name(self.component_type)}, ordering={self.ordering})>"


class CaseSequenceTracker(Base, ULIDPrimaryKeyMixin, TimeStampMixin):
    """Tracks sequence numbers for case number generation.

    Each configuration maintains its own sequence counter:
    - SEQUENCE_MONTH: Tracks by year_month (YYYYMM)
    - SEQUENCE_YEAR: Tracks by year (YYYY)
    - SEQUENCE_RUNNING: Tracks only by config_id (year and year_month are null)
    """

    __tablename__ = "case_sequence_trackers"

    config_id: Mapped[str] = mapped_column(
        ForeignKey("case_number_configurations.id"), nullable=False
    )
    year_month: Mapped[Optional[str]] = mapped_column(
        String(6), nullable=True
    )  # Format: YYYYMM
    year: Mapped[Optional[str]] = mapped_column(
        String(4), nullable=True
    )  # Format: YYYY
    current_value: Mapped[int] = mapped_column(Integer, default=1)

    # Relationships
    config: Mapped["CaseNumberConfiguration"] = relationship(
        "CaseNumberConfiguration", back_populates="sequence_trackers"
    )

    __table_args__ = (
        # Unique constraint for monthly sequences
        UniqueConstraint("config_id", "year_month", name="uq_tracker_config_month"),
        # Unique constraint for yearly sequences
        UniqueConstraint("config_id", "year", name="uq_tracker_config_year"),
        # Unique constraint for running sequences
        UniqueConstraint("config_id", name="uq_tracker_config_running"),
    )

    def __repr__(self) -> str:
        """String representation of the case sequence tracker."""
        if self.year_month:
            return f"<CaseSequenceTracker(id={self.id}, year_month={self.year_month}, current={self.current_value})>"
        elif self.year:
            return f"<CaseSequenceTracker(id={self.id}, year={self.year}, current={self.current_value})>"
        else:
            return f"<CaseSequenceTracker(id={self.id}, running=True, current={self.current_value})>"


class Case(Base, ULIDPrimaryKeyMixin, TimeStampMixin):
    """Main case table."""

    __tablename__ = "cases"

    case_version: Mapped[str | None] = mapped_column(String(50), default="0.0")
    status: Mapped[str | None] = mapped_column(String(50))
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.id", name="fk_cases_client_id")
    )
    latest_recieved_date: Mapped[datetime] = mapped_column()
    initial_recieved_date: Mapped[datetime] = mapped_column()
    corporate_recieved_date: Mapped[datetime] = mapped_column()
    primary_country_id: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_primary_country_id")
    )
    country_of_detection_id: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_country_of_detection_id")
    )
    locally_expedited: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_locally_expedited")
    )
    medically_confirmed: Mapped[bool | None] = mapped_column()
    case_classification: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_case_classification")
    )
    case_number: Mapped[str] = mapped_column(String(255))
    config_id: Mapped[str | None] = mapped_column(
        ForeignKey("case_number_configurations.id")
    )
    previously_reported: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_previously_reported")
    )
    meta_data: Mapped[dict | None] = mapped_column(JSON)

    # Relationships
    config: Mapped["CaseNumberConfiguration"] = relationship(
        "CaseNumberConfiguration", back_populates="cases"
    )
    client: Mapped["Clients"] = relationship("Clients", back_populates="cases")
    previously_reported_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[previously_reported], lazy="joined"
    )
    primary_country: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[primary_country_id], lazy="joined"
    )
    country_of_detection: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[country_of_detection_id], lazy="joined"
    )
    locally_expedited_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[locally_expedited], lazy="joined"
    )
    case_classification_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[case_classification], lazy="joined"
    )
    report_source: Mapped[List["ReportSourceModel"]] = relationship(
        "ReportSourceModel", back_populates="case", cascade="all, delete-orphan"
    )
    report_duplicate: Mapped[List["ReportDuplicateModel"]] = relationship(
        "ReportDuplicateModel", back_populates="case", cascade="all, delete-orphan"
    )
    case_numbers: Mapped["CaseNumbersModel"] = relationship(
        "CaseNumbersModel", back_populates="case", cascade="all, delete-orphan"
    )
    link_report: Mapped[List["LinkReportModel"]] = relationship(
        "LinkReportModel", back_populates="case", cascade="all, delete-orphan"
    )
    case_report_information: Mapped["CaseReportInformationModel"] = relationship(
        "CaseReportInformationModel",
        back_populates="case",
        cascade="all, delete-orphan",
    )
    report_source: Mapped["ReportSourceModel"] = relationship(
        "ReportSourceModel", back_populates="case", cascade="all, delete-orphan"
    )
    sender_diagnosis: Mapped[List["SenderDiagnosisModel"]] = relationship(
        "SenderDiagnosisModel", back_populates="case", cascade="all, delete-orphan"
    )
    sender_comments: Mapped[List["SenderCommentsModel"]] = relationship(
        "SenderCommentsModel", back_populates="case", cascade="all, delete-orphan"
    )
    reporters: Mapped[List["ReporterInfoModel"]] = relationship(
        "ReporterInfoModel", back_populates="case", cascade="all, delete-orphan"
    )
    aer_sources: Mapped[List["AERSourceModel"]] = relationship(
        "AERSourceModel", back_populates="case", cascade="all, delete-orphan"
    )
    literatures: Mapped[List["CaseLiteratureModel"]] = relationship(
        "CaseLiteratureModel", back_populates="case", cascade="all, delete-orphan"
    )
    laboratory_tests: Mapped[List["LaboratoryModel"]] = relationship(
        "LaboratoryModel", back_populates="case", cascade="all, delete-orphan"
    )
    clinical_study: Mapped["CaseClinicalStudyModel"] = relationship(
        "CaseClinicalStudyModel", back_populates="case", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """String representation of the case."""
        return f"<Case(id={self.id}, case_number={self.case_number})>"


class LinkReportModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for linking cases to other models."""

    __tablename__ = "link_report"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    link_report_number: Mapped[str | None] = mapped_column(String(50))
    link_aer_number: Mapped[str | None] = mapped_column(String(50))
    reason_for_linking: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_reason_for_linking")
    )

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="link_report")
    reason_for_linking_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[reason_for_linking], lazy="joined"
    )


class ReportDuplicateModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for report duplicate."""

    __tablename__ = "report_duplicate"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    duplicate_source: Mapped[str | None] = mapped_column(String(50))
    duplicate_number: Mapped[str | None] = mapped_column(String(50))
    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="report_duplicate")


class CaseNumbersModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for case numbers."""

    __tablename__ = "case_numbers"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    safety_report_id: Mapped[str | None] = mapped_column(String(128))
    authority_no: Mapped[str | None] = mapped_column(String(128))
    company_no: Mapped[str | None] = mapped_column(String(128))
    local_reference_number: Mapped[str | None] = mapped_column(String(128))
    mah_identification: Mapped[str | None] = mapped_column(String(128))
    other_reference_number: Mapped[str | None] = mapped_column(String(128))
    first_sender_of_case_id: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_first_sender_of_case")
    )
    fda_device_reference_numbers: Mapped[str | None] = mapped_column(String(128))
    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="case_numbers")
    first_sender_of_case: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[first_sender_of_case_id], lazy="joined"
    )


class CaseReportInformationModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for case report information."""

    __tablename__ = "case_report_information"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    aer_status_id: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_aer_status")
    )
    invalid_case: Mapped[bool] = mapped_column(default=False)
    comment_for_invalid_case: Mapped[str | None] = mapped_column(String(128))
    comment_for_invalid_text: Mapped[str | None] = mapped_column(String(128))
    aer_lock_status: Mapped[bool] = mapped_column(default=False)
    case_locked_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    locked_reason: Mapped[str | None] = mapped_column(String(128))
    additional_documents: Mapped[bool] = mapped_column(default=False)
    report_for_nullification: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_report_for_nullification")
    )
    reason_for_nullification: Mapped[str | None] = mapped_column(String(128))
    deletion_status: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_deletion_status")
    )
    comment_for_deletion: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_comment_for_deletion")
    )

    # Relationships
    case: Mapped["Case"] = relationship(
        "Case", back_populates="case_report_information"
    )
    aer_status: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[aer_status_id], lazy="joined"
    )
    report_for_nullification_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[report_for_nullification], lazy="joined"
    )
    deletion_status_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[deletion_status], lazy="joined"
    )
    comment_for_deletion_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[comment_for_deletion], lazy="joined"
    )


class ReportSourceModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for report source."""

    __tablename__ = "report_source"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    type_of_report_id: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_type_of_report")
    )
    report_source_id: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_cases_report_source")
    )

    # relationships
    case: Mapped["Case"] = relationship("Case", back_populates="report_source")
    type_of_report: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[type_of_report_id], lazy="joined"
    )
    report_source: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[report_source_id], lazy="joined"
    )


class SenderDiagnosisModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for sender diagnosis."""

    __tablename__ = "sender_diagnosis"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    reported_term: Mapped[str | None] = mapped_column(String(128))

    # MedDRA fields moved from MedDRA table
    llt_code: Mapped[str | None] = mapped_column(String(8))
    llt_description: Mapped[str | None] = mapped_column(String(256))
    pt_code: Mapped[str | None] = mapped_column(String(8))
    pt_description: Mapped[str | None] = mapped_column(String(256))
    primary_soc_code: Mapped[str | None] = mapped_column(String(8))
    primary_soc_description: Mapped[str | None] = mapped_column(String(256))
    meddra_version: Mapped[str | None] = mapped_column(String(10))

    # relationships
    case: Mapped["Case"] = relationship("Case", back_populates="sender_diagnosis")


class SenderCommentsModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for sender comments."""

    __tablename__ = "sender_comments"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    comment_language: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_sender_comments_comment_language")
    )
    comment_text: Mapped[str | None] = mapped_column(String(128))

    # relationships
    case: Mapped["Case"] = relationship("Case", back_populates="sender_comments")
    comment_language_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[comment_language], lazy="joined"
    )


class AERSourceModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for AER source."""

    __tablename__ = "aer_source"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    source_id: Mapped[str] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_aer_source_lookup")
    )
    is_primary_source: Mapped[bool] = mapped_column(default=False)

    # relationships
    case: Mapped["Case"] = relationship("Case", back_populates="aer_sources")
    source: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[source_id], lazy="joined"
    )
