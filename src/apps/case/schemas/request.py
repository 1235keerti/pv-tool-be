from datetime import date, datetime
from typing import Any, List, Optional

from fastapi import UploadFile
from pydantic import Field, field_validator
from ulid import ULID

from apps.case.exceptions import (
    DuplicateOrderingError,
    InvalidDateFilterException,
    InvalidOrderingSequenceError,
    InvalidULIDFormatError,
    MultipleSequenceTypesError,
)
from apps.case.types.common_types import (
    CaseProcessingMethod,
    CaseStatus,
    ReporterTypeEnums,
)
from apps.case.types.component_types import ComponentType
from apps.document_intake.models.document_intake import (
    DocumentIntakeSource,
    DocumentIntakeStatus,
)
from apps.master_modules.exception import InvalidRequestException
from constants import messages
from core.types import DocumentType
from core.utils.schema import CamelCaseModel


class CaseIntakeHistoryFilter(CamelCaseModel):
    """Filter parameters for case intake history listing."""

    processing_id: Optional[str] = None
    source: Optional[DocumentIntakeSource] = None
    intake_by: Optional[str] = None
    date_of_intake_from: Optional[datetime] = None
    date_of_intake_to: Optional[datetime] = None
    code: Optional[DocumentType] = None
    status: Optional[DocumentIntakeStatus] = None
    page: int = 1
    page_size: int = 10


class CaseNumberComponentCreate(CamelCaseModel):
    """Schema for creating a case number component."""

    component_type: ComponentType = Field(..., description="Type of the component")
    size: Optional[int] = Field(
        None, description="Size of the component (if applicable)"
    )
    prompt: Optional[str] = Field(
        None, description="Prompt text for PROMPT type components"
    )
    ordering: int = Field(..., description="Order of the component in the case number")

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, prompt: Optional[str], info) -> Optional[str]:
        """Validate that prompt is provided for PROMPT type components.

        Args:
            prompt: The prompt text
            info: Validation context containing other field values

        Returns:
            The validated prompt text

        Raises:
            ValueError: If prompt is required but not provided
        """
        component_type = info.data.get("component_type")
        if component_type == ComponentType.PROMPT and not prompt.strip():
            raise ValueError("Prompt is required for PROMPT type components")
        if (
            component_type == ComponentType.PROMPT
            and len(prompt) > messages.MAX_PROMPT_LENGTH
        ):
            raise ValueError(
                f"Prompt must be less than {messages.MAX_PROMPT_LENGTH} characters"
            )
        return prompt.strip() if prompt else ""


class CaseNumberConfigurationCreate(CamelCaseModel):
    """Schema for creating a case number configuration."""

    components: List[CaseNumberComponentCreate] = Field(
        ..., description="List of components that make up the case number"
    )
    separator: Optional[str] = Field(
        None,
        description="Separator between components. Required when there are multiple components.",
    )

    @field_validator("separator")
    @classmethod
    def validate_separator(cls, separator: Optional[str], info) -> Optional[str]:
        """Validate separator based on number of components and max length."""
        components = info.data.get("components", [])
        if len(components) > 1 and not separator.strip():
            raise ValueError("Separator is required when there are multiple components")
        if separator and len(separator) > messages.MAX_SEPARATOR_LENGTH:
            raise ValueError(
                f"Separator must be at most {messages.MAX_SEPARATOR_LENGTH} characters"
            )
        return separator.strip() if separator else ""

    @field_validator("components")
    @classmethod
    def validate_sequence_types(
        cls, components: List[CaseNumberComponentCreate]
    ) -> List[CaseNumberComponentCreate]:
        """Validate that only one type of sequence component is used.

        Args:
            components: List of components to validate

        Returns:
            The validated components list

        Raises:
            MultipleSequenceTypesError: If multiple sequence types are found
        """
        sequence_types = {
            ComponentType.SEQUENCE_MONTH,
            ComponentType.SEQUENCE_YEAR,
            ComponentType.SEQUENCE_RUNNING,
        }
        found_sequences = {
            c.component_type for c in components if c.component_type in sequence_types
        }
        if len(found_sequences) > 1:
            raise MultipleSequenceTypesError
        return components

    @field_validator("components")
    @classmethod
    def validate_unique_ordering(
        cls, components: List[CaseNumberComponentCreate]
    ) -> List[CaseNumberComponentCreate]:
        """Validate that ordering numbers are unique.

        Args:
            components: List of components to validate

        Returns:
            The validated components list

        Raises:
            DuplicateOrderingError: If duplicate ordering numbers are found
        """
        order_numbers = {}
        for component in components:
            if component.ordering in order_numbers:
                raise DuplicateOrderingError
            order_numbers[component.ordering] = component
        return components

    @field_validator("components")
    @classmethod
    def validate_ordering_sequence(
        cls, components: List[CaseNumberComponentCreate]
    ) -> List[CaseNumberComponentCreate]:
        """Validate that ordering numbers form a continuous sequence starting from 1.

        Args:
            components: List of components to validate

        Returns:
            The validated components list

        Raises:
            InvalidOrderingSequenceError: If sequence is not continuous or doesn't start from 1
        """
        if not components:
            raise InvalidOrderingSequenceError

        orders = sorted(c.ordering for c in components)
        expected = list(range(1, len(components) + 1))

        if orders != expected:
            raise InvalidOrderingSequenceError

        return components


class CaseCreate(CamelCaseModel):
    """Schema for creating a new case."""

    meta_data: Optional[dict] = Field(
        None, description="Additional metadata for the case"
    )


class AdminInfoUpdate(CamelCaseModel):
    """Schema for updating admin info section."""

    latest_recieved_date: Optional[datetime] = None
    corporate_recieved_date: Optional[datetime] = None
    primary_country_id: Optional[str] = None
    country_of_detection_id: Optional[str] = None
    previously_reported: Optional[str] = None

    locally_expedited: Optional[str] = None
    case_classification: Optional[str] = None
    medically_confirmed: Optional[bool] = None

    @field_validator(
        "primary_country_id",
        "country_of_detection_id",
        "locally_expedited",
        "case_classification",
        "previously_reported",
    )
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate that the field is a valid ULID if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise InvalidULIDFormatError
        return v


class AERSourceUpdate(CamelCaseModel):
    """Schema for creating AER source."""

    source_id: str
    is_primary_source: bool = False


class ReportSourceUpdate(CamelCaseModel):
    """Schema for updating report source."""

    type_of_report_id: Optional[str] = None
    report_source_id: Optional[str] = None
    aer_sources: Optional[List[AERSourceUpdate]] = None


class ReportDuplicateUpdate(CamelCaseModel):
    """Schema for updating duplicate source section."""

    id: Optional[str] = None
    duplicate_source: Optional[str] = None
    duplicate_number: Optional[str] = None


class CaseNumbersUpdate(CamelCaseModel):
    """Schema for updating case numbers section."""

    safety_report_id: Optional[str] = None
    authority_no: Optional[str] = None
    company_no: Optional[str] = None
    local_reference_number: Optional[str] = None
    mah_identification: Optional[str] = None
    other_reference_number: Optional[str] = None
    first_sender_of_case_id: Optional[str] = None
    fda_device_reference_numbers: Optional[str] = None

    @field_validator("first_sender_of_case_id")
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise InvalidULIDFormatError
        return v


class LinkReportUpdate(CamelCaseModel):
    """Schema for updating link report section."""

    id: Optional[str] = None  # For updating existing entries
    link_report_number: Optional[str] = None
    link_aer_number: Optional[str] = None
    reason_for_linking: Optional[str] = None

    @field_validator("id", "reason_for_linking")
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID and reason_for_linking if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise ValueError("Invalid ULID format")
        return v


class DuplicateSourceUpdate(CamelCaseModel):
    """Schema for updating duplicate source section."""

    duplicate_source: Optional[str] = None
    duplicate_number: Optional[str] = None


class CaseReportInformationUpdate(CamelCaseModel):
    """Schema for updating case report information section."""

    aer_status_id: Optional[str] = None
    additional_documents: Optional[bool] = None
    report_for_nullification: Optional[str] = None
    reason_for_nullification: Optional[str] = None
    deletion_status: Optional[str] = None
    comment_for_deletion: Optional[str] = None

    @field_validator("aer_status_id", "report_for_nullification", "deletion_status")
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise InvalidULIDFormatError
        return v


class SenderDiagnosisUpdate(CamelCaseModel):
    """Schema for updating sender diagnosis section."""

    id: Optional[str] = None  # For updating existing entries
    reported_term: Optional[str] = None
    llt_code: Optional[str] = None
    llt_description: Optional[str] = None
    pt_code: Optional[str] = None
    pt_description: Optional[str] = None
    primary_soc_code: Optional[str] = None
    primary_soc_description: Optional[str] = None
    meddra_version: Optional[str] = None

    @field_validator("id")
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise InvalidULIDFormatError
        return v


class SenderCommentsUpdate(CamelCaseModel):
    """Schema for updating sender comments section."""

    id: Optional[str] = None  # For updating existing entries
    comment_language: Optional[str] = None
    comment_text: Optional[str] = None

    @field_validator("id")
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise ValueError("Invalid ULID format")
        return v


class ReporterInfoUpdate(CamelCaseModel):
    """Schema for updating reporter information."""

    id: Optional[str] = None  # For updating existing entries
    role: Optional[ReporterTypeEnums] = None
    primary_reporter: Optional[bool] = None
    do_not_report_name: Optional[bool] = None
    consent_to_contact: Optional[bool] = None
    primary_source_req_submission: Optional[bool] = None
    title: Optional[str] = None
    last_name: Optional[str] = None
    first_name: Optional[str] = None
    middle_initial: Optional[str] = None
    is_health_care_professional: Optional[bool] = None
    is_hcp_manual: Optional[bool] = None
    sex: Optional[str] = None
    reporter_type: Optional[str] = None
    department: Optional[str] = None
    hospital_org_name: Optional[str] = None
    highest_qualification: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    zip_code: Optional[str] = None
    residence_phone: Optional[str] = None
    office_phone: Optional[str] = None
    fax_no: Optional[str] = None
    email: Optional[str] = None
    spain_state: Optional[str] = None
    country: Optional[str] = None

    @field_validator("id", "spain_state", "country", "sex", "reporter_type")
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise InvalidULIDFormatError
        return v


class CaseDetailsData(CamelCaseModel):
    """Schema for case details data containing all sections."""

    admin_info: Optional[AdminInfoUpdate] = Field(
        None, description="Admin info section updates"
    )
    report_source: Optional[ReportSourceUpdate] = None
    case_numbers: Optional[CaseNumbersUpdate] = None
    report_duplicate: Optional[List[ReportDuplicateUpdate]] = None
    case_report_information: Optional[CaseReportInformationUpdate] = None
    link_report: Optional[List[LinkReportUpdate]] = None
    sender_diagnosis: Optional[List[SenderDiagnosisUpdate]] = Field(
        None, description="Sender diagnosis section updates"
    )
    sender_comments: Optional[List[SenderCommentsUpdate]] = Field(
        None, description="Sender comments section updates"
    )

    @field_validator("*")
    @classmethod
    def validate_at_least_one_section(cls, v: Optional[Any], info) -> Optional[Any]:
        """Validate that at least one section is being updated."""
        # Check if the current field has a value
        if info.field_name == "admin_info" and v is not None:
            # For admin_info, check if it has any values set
            update_data = v.model_dump(exclude_unset=True)
            if update_data:
                return v

        # If we get here and it's the last field being validated,
        # check if any other fields have values
        if info.field_name == "admin_info":  # Last field in our current schema
            all_fields_empty = True
            for field_name, field_value in info.data.items():
                if field_value is not None:
                    update_data = field_value.model_dump(exclude_unset=True)
                    if update_data:
                        all_fields_empty = False
                        break

            if all_fields_empty:
                raise InvalidRequestException

        return v


class CaseDetailsUpdateData(CamelCaseModel):
    """Schema for case details update data."""

    admin_info: Optional[AdminInfoUpdate] = None
    link_report: Optional[List[LinkReportUpdate]] = None
    report_duplicate: Optional[List[ReportDuplicateUpdate]] = None
    case_report_information: Optional[CaseReportInformationUpdate] = None
    report_source: Optional[ReportSourceUpdate] = None
    sender_diagnosis: Optional[List[SenderDiagnosisUpdate]] = None
    sender_comments: Optional[List[SenderCommentsUpdate]] = None


class CaseLiteratureUpdate(CamelCaseModel):
    """Schema for updating case literature."""

    id: Optional[str] = None
    article_title: Optional[str] = None
    journal_title: Optional[str] = None
    publication_date: Optional[date] = None
    edition: Optional[str] = None
    literature_reference: Optional[str] = None
    doi_name: Optional[str] = None
    page_no: Optional[str] = None


class CaseStudyRegistrationUpdate(CamelCaseModel):
    """Schema for updating case study registration."""

    id: Optional[str] = None
    registration_number: Optional[str] = None
    country: Optional[str] = None


class CaseClinicalStudyUpdate(CamelCaseModel):
    """Schema for updating case clinical study."""

    id: Optional[str] = None
    protocol_no: Optional[str] = None
    eudract_no: Optional[str] = None
    study_identification_fda: Optional[str] = None
    study_identification_eudract: Optional[str] = None
    study_type: Optional[str] = None
    study_description: Optional[str] = None
    patient_no: Optional[str] = None
    treatment_arm: Optional[str] = None
    code_broken_id: Optional[str] = None
    primary_test_compound: Optional[str] = None
    study_phase: Optional[str] = None
    other_examination_details: Optional[str] = None
    site_no: Optional[str] = None
    randomization_no: Optional[str] = None
    center_no: Optional[str] = None
    study_design: Optional[str] = None
    blinding_technique: Optional[str] = None
    study_registrations: Optional[List[CaseStudyRegistrationUpdate]] = None

    @field_validator(
        "id",
        "study_type",
        "treatment_arm",
        "code_broken_id",
        "study_phase",
        "study_design",
        "blinding_technique",
    )
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID and lookup fields if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise ValueError("Invalid ULID format")
        return v


class LaboratoryUpdate(CamelCaseModel):
    """Schema for updating laboratory test section."""

    id: Optional[str] = None  # For updating existing entries
    test_date: Optional[str] = None
    test_name: Optional[str] = None
    test_result: Optional[str] = None
    test_result_unit: Optional[str] = None
    test_result_unit_text: Optional[str] = None
    normal_value_high: Optional[str] = None
    normal_value_low: Optional[str] = None
    test_result_code: Optional[str] = None
    result_unstructured_data: Optional[str] = None
    more_info: Optional[bool] = None
    comments: Optional[str] = None

    # MedDRA fields
    llt_code: Optional[str] = None
    llt_description: Optional[str] = None
    pt_code: Optional[str] = None
    pt_description: Optional[str] = None
    primary_soc_code: Optional[str] = None
    primary_soc_description: Optional[str] = None
    meddra_version: Optional[str] = None

    @field_validator("id", "test_result_unit", "test_result_code")
    @classmethod
    def validate_ulid(cls, v: Optional[str]) -> Optional[str]:
        """Validate ULID format for ID and lookup fields if provided."""
        if v is not None:
            try:
                ULID.from_str(v)
            except ValueError:
                raise ValueError("Invalid ULID format")
        return v


class CaseDetailsUpdate(CamelCaseModel):
    """Schema for case details update."""

    case_details: Optional[CaseDetailsData] = None
    reporter_info: Optional[List[ReporterInfoUpdate]] = None
    literatures: Optional[List[CaseLiteratureUpdate]] = None
    clinical_study: Optional[CaseClinicalStudyUpdate] = None
    laboratory_tests: Optional[List[LaboratoryUpdate]] = None


class CaseListFilter(CamelCaseModel):
    """Filter parameters for case listing."""

    case_number: Optional[str] = Field(None, description="Filter by case number")
    status: Optional[CaseStatus] = Field(None, description="Filter by case status")
    ird_from: Optional[datetime] = Field(None, description="Filter by IRD from date")
    ird_to: Optional[datetime] = Field(None, description="Filter by IRD to date")
    lrd_from: Optional[datetime] = Field(None, description="Filter by LRD from date")
    lrd_to: Optional[datetime] = Field(None, description="Filter by LRD to date")

    @field_validator("ird_to")
    @classmethod
    def validate_ird_dates(cls, ird_to: Optional[datetime], info) -> Optional[datetime]:
        """Validate that both IRD from and to dates are provided."""
        ird_from = info.data.get("ird_from")
        if (ird_from is None and ird_to is not None) or (
            ird_from is not None and ird_to is None
        ):
            raise InvalidDateFilterException
        if ird_from and ird_to and ird_from > ird_to:
            raise InvalidDateFilterException
        return ird_to

    @field_validator("lrd_to")
    @classmethod
    def validate_lrd_dates(cls, lrd_to: Optional[datetime], info) -> Optional[datetime]:
        """Validate that both LRD from and to dates are provided."""
        lrd_from = info.data.get("lrd_from")
        if (lrd_from is None and lrd_to is not None) or (
            lrd_from is not None and lrd_to is None
        ):
            raise InvalidDateFilterException
        if lrd_from and lrd_to and lrd_from > lrd_to:
            raise InvalidDateFilterException
        return lrd_to


class CaseIntakeCreate(CamelCaseModel):
    """Schema for case intake creation."""

    processing_method: CaseProcessingMethod = Field(
        ..., description="Method to process the case (automatic/manual)"
    )
    files: list[UploadFile] = Field(
        ..., description="List of Excel files to process. Maximum 10 files allowed."
    )

    @field_validator("files")
    @classmethod
    def validate_files(cls, v: list[UploadFile]) -> list[UploadFile]:
        """Validate file uploads."""
        if not v:
            raise ValueError("At least one file is required")
        if len(v) > 10:
            raise ValueError("Maximum 10 files allowed")

        allowed_types = {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # .xlsx
            "application/vnd.ms-excel",  # .xls
        }

        for file in v:
            if file.content_type not in allowed_types:
                raise ValueError("Only Excel files (.xlsx, .xls) are allowed")

        return v
