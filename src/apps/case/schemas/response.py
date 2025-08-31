from datetime import datetime
from typing import List, Optional

from pydantic import ConfigDict, Field

from apps.case.types.component_types import ComponentType
from apps.document_intake.models.document_intake import (
    DocumentIntakeSource,
    DocumentIntakeStatus,
)
from core.utils.schema import CamelCaseModel


class CaseNumberComponentResponse(CamelCaseModel):
    """Response schema for case number component."""

    id: str = Field(..., description="Component ID")
    component_type: ComponentType = Field(..., description="Type of the component")
    size: Optional[int] = Field(None, description="Size of the component")
    prompt: Optional[str] = Field(None, description="Prompt text for PROMPT type")
    ordering: int = Field(..., description="Component order")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    @property
    def display_type(self) -> str:
        """Get display name for component type.

        Returns:
            The human-readable display name for the component type
        """
        return ComponentType.get_display_name(self.component_type)


class CaseNumberConfigurationResponse(CamelCaseModel):
    """Response schema for case number configuration."""

    id: str = Field(..., description="Configuration ID")
    name: str = Field(..., description="Configuration name")
    separator: str = Field(..., description="Component separator")
    is_active: bool = Field(..., description="Active status")
    components: List[CaseNumberComponentResponse] = Field(
        ..., description="Configuration components"
    )
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class CaseResponse(CamelCaseModel):
    """Response schema for case."""

    id: str = Field(..., description="Case ID")
    case_number: str = Field(..., description="Generated case number")
    config_id: str = Field(..., description="Configuration ID used")
    version: str = Field(..., description="Case version")
    meta_data: Optional[dict] = Field(None, description="Additional metadata")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class CaseIntakeHistoryItem(CamelCaseModel):
    """Schema for a single case intake history item."""

    request_id: str = Field(..., alias="processing_id", description="Processing ID")
    source: DocumentIntakeSource
    intake_by: str | None
    created_at: datetime
    code: str = Field(..., alias="document_type", description="Document type code")
    status: DocumentIntakeStatus
    error_message: str | None


class CaseIntakeHistoryListResponse(CamelCaseModel):
    """Response schema for case intake history listing."""

    items: list[CaseIntakeHistoryItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class LookupValueResponse(CamelCaseModel):
    """Response schema for lookup values."""

    id: str
    name: str
    model_config = ConfigDict(from_attributes=True)


class ClientResponse(CamelCaseModel):
    """Response schema for client details."""

    id: str
    name: str
    model_config = ConfigDict(from_attributes=True)


class ReportSourceResponse(CamelCaseModel):
    """Response schema for report source details."""

    # Include lookup value details
    type_of_report: Optional[LookupValueResponse] = None
    report_source: Optional[LookupValueResponse] = None
    model_config = ConfigDict(from_attributes=True)


class ReportDuplicateResponse(CamelCaseModel):
    """Response schema for report duplicate details."""

    previously_reported: bool
    safety_report_id: Optional[str] = None
    authority_no: Optional[str] = None
    company_no: Optional[str] = None
    local_reference_number: Optional[str] = None
    mah_identification: Optional[str] = None
    other_reference_number: Optional[str] = None
    first_sender_of_case_id: Optional[str] = None
    fda_device_reference_numbers: Optional[str] = None
    # Include lookup value details
    first_sender_of_case: Optional[LookupValueResponse] = None
    model_config = ConfigDict(from_attributes=True)


class LinkReportResponse(CamelCaseModel):
    """Response schema for link report details."""

    id: str
    link_report_number: Optional[str] = None
    link_aer_number: Optional[str] = None
    reason_for_linking: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class AdminInfoResponse(CamelCaseModel):
    """Response schema for admin info section."""

    case_version: Optional[str] = None
    status: Optional[str] = None
    client: Optional[ClientResponse] = None
    lastest_recieved_date: Optional[datetime] = None
    initial_recieved_date: Optional[datetime] = None
    corporate_recieved_date: Optional[datetime] = None
    medically_confirmed: Optional[bool] = None

    # Include lookup value details
    primary_country: Optional[LookupValueResponse] = None
    country_of_detection: Optional[LookupValueResponse] = None
    locally_expedited_lookup: Optional[LookupValueResponse] = None
    case_classification_lookup: Optional[LookupValueResponse] = None
    model_config = ConfigDict(from_attributes=True)


class DuplicateSourceResponse(CamelCaseModel):
    """Response schema for duplicate source details."""

    duplicate_source: Optional[str] = None
    duplicate_number: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class CaseReportInformationResponse(CamelCaseModel):
    """Response schema for case report information details."""

    invalid_case: bool = False
    comment_for_invalid_case: Optional[str] = None
    comment_for_invalid_text: Optional[str] = None
    aer_lock_status: bool = False
    case_locked_by: Optional[str] = None
    locked_reason: Optional[str] = None
    additional_documents: bool = False
    reason_for_nullification: Optional[str] = None
    deletion_status: Optional[str] = None
    comment_for_deletion: Optional[str] = None

    # Include lookup value details
    aer_status: Optional[LookupValueResponse] = None
    report_for_nullification_lookup: Optional[LookupValueResponse] = None
    deletion_status_lookup: Optional[LookupValueResponse] = None
    model_config = ConfigDict(from_attributes=True)


class MeddraTermResponse(CamelCaseModel):
    """Response schema for MedDRA term details."""

    id: str
    llt_code: Optional[str] = None
    pt_code: Optional[str] = None
    primary_soc_code: Optional[str] = None
    meddra_version: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class SenderDiagnosisResponse(CamelCaseModel):
    """Response schema for sender diagnosis details."""

    id: Optional[str] = None
    reported_term: Optional[str] = None
    meddra_term_id: Optional[str] = None
    meddra_term: Optional[MeddraTermResponse] = None
    model_config = ConfigDict(from_attributes=True)


class SenderCommentsResponse(CamelCaseModel):
    """Response schema for sender comments details."""

    comment_language: Optional[str] = None
    comment_text: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class CaseDetailsResponse(CamelCaseModel):
    """Response schema for case details."""

    id: str
    case_number: str

    # Organize data by sections
    admin_info: AdminInfoResponse
    link_report: Optional[List[LinkReportResponse]] = None
    duplicate_source: Optional[List[DuplicateSourceResponse]] = None
    report_duplicate: Optional[ReportDuplicateResponse] = None
    case_report_information: Optional[CaseReportInformationResponse] = None
    report_source: Optional[ReportSourceResponse] = None
    sender_diagnosis: Optional[List[SenderDiagnosisResponse]] = None
    sender_comments: Optional[List[SenderCommentsResponse]] = None

    model_config = ConfigDict(from_attributes=True)
