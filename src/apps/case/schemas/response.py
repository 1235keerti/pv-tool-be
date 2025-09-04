from datetime import datetime
from typing import List, Optional

from pydantic import ConfigDict, Field

from apps.case.types.common_types import CaseProcessingMethod, CaseStatus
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


class AERSourceResponse(CamelCaseModel):
    """Response schema for AER source."""

    id: str
    is_primary_source: bool
    source: Optional[LookupValueResponse] = None
    model_config = ConfigDict(from_attributes=True)


class ReportSourceResponse(CamelCaseModel):
    """Response schema for report source details."""

    type_of_report: Optional[LookupValueResponse] = None
    report_source: Optional[LookupValueResponse] = None
    aer_sources: Optional[List[AERSourceResponse]] = None
    model_config = ConfigDict(from_attributes=True)


class ReportDuplicateResponse(CamelCaseModel):
    """Response schema for duplicate source details."""

    id: Optional[str] = None
    duplicate_source: Optional[str] = None
    duplicate_number: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class CaseNumbersResponse(CamelCaseModel):
    """Response schema for case numbers details."""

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
    reason_for_linking_lookup: Optional[LookupValueResponse] = None

    model_config = ConfigDict(from_attributes=True)


class AdminInfoResponse(CamelCaseModel):
    """Response schema for admin info section."""

    case_version: Optional[str] = None
    status: Optional[str] = None
    client: Optional[ClientResponse] = None
    latest_recieved_date: Optional[datetime] = None
    initial_recieved_date: Optional[datetime] = None
    corporate_recieved_date: Optional[datetime] = None
    medically_confirmed: Optional[bool] = None
    previously_reported_lookup: Optional[LookupValueResponse] = None

    # Include lookup value details
    primary_country: Optional[LookupValueResponse] = None
    country_of_detection: Optional[LookupValueResponse] = None
    locally_expedited_lookup: Optional[LookupValueResponse] = None
    case_classification_lookup: Optional[LookupValueResponse] = None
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

    # Include lookup value details
    aer_status: Optional[LookupValueResponse] = None
    report_for_nullification_lookup: Optional[LookupValueResponse] = None
    deletion_status_lookup: Optional[LookupValueResponse] = None
    comment_for_deletion_lookup: Optional[LookupValueResponse] = None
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

    # MedDRA fields
    llt_code: Optional[str] = None
    llt_description: Optional[str] = None
    pt_code: Optional[str] = None
    pt_description: Optional[str] = None
    primary_soc_code: Optional[str] = None
    primary_soc_description: Optional[str] = None
    meddra_version: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class SenderCommentsResponse(CamelCaseModel):
    """Response schema for sender comments."""

    id: str
    comment_language: Optional[LookupValueResponse] = None
    comment_text: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ReporterInfoResponse(CamelCaseModel):
    """Response schema for reporter information."""

    id: str
    role: Optional[str] = None
    primary_reporter: bool = False
    do_not_report_name: bool = False
    consent_to_contact: bool = False
    primary_source_req_submission: bool = False
    title: Optional[str] = None
    last_name: Optional[str] = None
    first_name: Optional[str] = None
    middle_initial: Optional[str] = None
    is_health_care_professional: bool = False
    is_hcp_manual: bool = False
    hospital_org_name: Optional[str] = None
    highest_qualification: Optional[str] = None
    department: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    residence_phone: Optional[str] = None
    office_phone: Optional[str] = None
    fax_no: Optional[str] = None
    email: Optional[str] = None
    spain_state: Optional[LookupValueResponse] = None
    country: Optional[LookupValueResponse] = None
    sex: Optional[LookupValueResponse] = None
    reporter_type: Optional[LookupValueResponse] = None

    model_config = ConfigDict(from_attributes=True)


class CaseLiteratureResponse(CamelCaseModel):
    """Response schema for case literature."""

    id: str
    article_title: Optional[str] = None
    journal_title: Optional[str] = None
    publication_date: Optional[str] = None
    edition: Optional[str] = None
    literature_reference: Optional[str] = None
    doi_name: Optional[str] = None
    page_no: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CaseStudyRegistrationResponse(CamelCaseModel):
    """Response schema for case study registration."""

    id: str
    registration_number: Optional[str] = None
    country: Optional[LookupValueResponse] = None

    model_config = ConfigDict(from_attributes=True)


class CaseClinicalStudyResponse(CamelCaseModel):
    """Response schema for case clinical study."""

    id: str
    protocol_no: Optional[str] = None
    eudract_no: Optional[str] = None
    study_identification_fda: Optional[str] = None
    study_identification_eudract: Optional[str] = None
    study_description: Optional[str] = None
    patient_no: Optional[str] = None
    treatment_arm: Optional[str] = None
    code_broken: Optional[LookupValueResponse] = None
    primary_test_compound: Optional[str] = None
    other_examination_details: Optional[str] = None
    site_no: Optional[str] = None
    randomization_no: Optional[str] = None
    center_no: Optional[str] = None

    # Lookup value responses
    study_type_lookup: Optional[LookupValueResponse] = None
    study_phase_lookup: Optional[LookupValueResponse] = None
    study_design_lookup: Optional[LookupValueResponse] = None
    blinding_technique_lookup: Optional[LookupValueResponse] = None

    study_registrations: Optional[List[CaseStudyRegistrationResponse]] = None
    model_config = ConfigDict(from_attributes=True)


class CaseDetails(CamelCaseModel):
    """Response schema for case details section."""

    id: str
    case_number: str
    admin_info: AdminInfoResponse
    link_report: Optional[List[LinkReportResponse]] = None
    case_numbers: Optional[CaseNumbersResponse] = None
    report_duplicate: Optional[List[ReportDuplicateResponse]] = None
    case_report_information: Optional[CaseReportInformationResponse] = None
    report_source: Optional[ReportSourceResponse] = None
    sender_diagnosis: Optional[List[SenderDiagnosisResponse]] = None
    sender_comments: Optional[List[SenderCommentsResponse]] = None

    model_config = ConfigDict(from_attributes=True)


class LaboratoryResponse(CamelCaseModel):
    """Response schema for laboratory test results."""

    id: str
    test_date: Optional[str] = None
    test_name: Optional[str] = None
    test_result: Optional[str] = None
    test_result_unit: Optional[LookupValueResponse] = None
    test_result_unit_text: Optional[str] = None
    normal_value_high: Optional[str] = None
    normal_value_low: Optional[str] = None
    test_result_code: Optional[LookupValueResponse] = None
    result_unstructured_data: Optional[str] = None
    more_info: bool = False
    comments: Optional[str] = None

    # MedDRA fields
    llt_code: Optional[str] = None
    llt_description: Optional[str] = None
    pt_code: Optional[str] = None
    pt_description: Optional[str] = None
    primary_soc_code: Optional[str] = None
    primary_soc_description: Optional[str] = None
    meddra_version: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CaseDetailsResponse(CamelCaseModel):
    """Response schema for case details."""

    case_details: CaseDetails
    reporter_info: Optional[List[ReporterInfoResponse]] = None
    literatures: Optional[List[CaseLiteratureResponse]] = None
    clinical_study: Optional[CaseClinicalStudyResponse] = None
    laboratory_tests: Optional[List[LaboratoryResponse]] = None

    model_config = ConfigDict(from_attributes=True)


class CaseListItem(CamelCaseModel):
    """Response schema for case list item."""

    id: str = Field(..., description="Case ID")
    case_number: str = Field(..., description="Case number")
    version: str = Field(..., description="Case version")
    status: CaseStatus = Field(..., description="Case status")
    ird: Optional[datetime] = Field(None, description="Initial Receipt Date")
    lrd: Optional[datetime] = Field(None, description="Latest Receipt Date")
    locked: bool = Field(False, description="Whether the case is locked")
    assigned_user: Optional[str] = Field(None, description="Assigned user")
    seriousness: Optional[str] = Field(None, description="Case seriousness")

    model_config = ConfigDict(from_attributes=True)


class CaseListResponse(CamelCaseModel):
    """Response schema for case listing."""

    items: list[CaseListItem] = Field(..., description="List of cases")
    total: int = Field(..., description="Total number of cases")
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Number of items per page")
    total_pages: int = Field(..., description="Total number of pages")


class CaseIntakeResponse(CamelCaseModel):
    """Response schema for case intake."""

    processing_id: str = Field(..., description="Unique ID for tracking the processing")
    processing_method: CaseProcessingMethod = Field(
        ..., description="Selected processing method"
    )
    total_files: int = Field(..., description="Total number of files uploaded")
    status: str = Field(
        default="processing", description="Current status of the processing"
    )
    message: str = Field(
        default="Files uploaded successfully and processing started",
        description="Status message",
    )

    model_config = ConfigDict(from_attributes=True)
