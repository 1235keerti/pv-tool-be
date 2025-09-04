import os
from datetime import datetime
from typing import Annotated, Any, List, Optional, Union

from fastapi import Depends, UploadFile
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy import Select, and_, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, load_only, selectinload
from ulid import ULID

from apps.ai_extraction.models.doctype import DocTypeModel
from apps.case.constants import messages
from apps.case.constants.messages import CASE_DETAILS_UPDATED_SUCCESSFULLY
from apps.case.exceptions import (
    CaseNotFoundError,
    ConfigurationNotFoundError,
    DuplicateConfigComponentsError,
    LookupValueNotFoundException,
    NoActiveConfigurationError,
)
from apps.case.models import (
    AERSourceModel,
    Case,
    CaseClinicalStudyModel,
    CaseLiteratureModel,
    CaseNumberComponent,
    CaseNumberConfiguration,
    CaseNumbersModel,
    CaseReportInformationModel,
    CaseSequenceTracker,
    CaseStudyRegistrationModel,
    LaboratoryModel,
    LinkReportModel,
    ReportDuplicateModel,
    ReportSourceModel,
    SenderCommentsModel,
    SenderDiagnosisModel,
)
from apps.case.models.reporter_info import ReporterInfoModel
from apps.case.schemas.request import (
    CaseDetailsUpdate,
    CaseIntakeHistoryFilter,
    CaseListFilter,
    CaseNumberComponentCreate,
    CaseNumberConfigurationCreate,
)
from apps.case.schemas.response import (
    AdminInfoResponse,
    AERSourceResponse,
    CaseClinicalStudyResponse,
    CaseDetails,
    CaseDetailsResponse,
    CaseIntakeHistoryItem,
    CaseListItem,
    CaseLiteratureResponse,
    CaseNumbersResponse,
    CaseReportInformationResponse,
    CaseStudyRegistrationResponse,
    LaboratoryResponse,
    LinkReportResponse,
    LookupValueResponse,
    ReportDuplicateResponse,
    ReporterInfoResponse,
    ReportSourceResponse,
    SenderCommentsResponse,
    SenderDiagnosisResponse,
)
from apps.case.types.common_types import CaseStatus, HealthCareProfessionalTypeEnums
from apps.case.types.component_types import ComponentType
from apps.clients.models.clients import Clients
from apps.document_intake.models.document_intake import DocumentIntakeHistory
from apps.master_modules.exception import InvalidRequestException
from apps.master_modules.models.setup import LookupValuesModel
from apps.media.models.media import Media
from config import settings
from constants.date_formats import DATE_ONLY, DATE_ONLY_DASH
from core.aws_client import s3_client
from core.db import db_session
from core.utils import logger
from core.utils.pagination import PaginatedResponse, PaginationParams
from core.utils.schema import SuccessResponse


def _get_component_signature(
    component: Union[CaseNumberComponent, CaseNumberComponentCreate]
) -> str:
    """Get a unique signature for a component based on its properties"""
    return f"{component.component_type}:{component.size or 'None'}:{component.prompt or 'None'}"


def _components_match(
    components1: List[Union[CaseNumberComponent, CaseNumberComponentCreate]],
    components2: List[Union[CaseNumberComponent, CaseNumberComponentCreate]],
) -> bool:
    """Check if two lists of components are equivalent (ignoring order)"""
    if len(components1) != len(components2):
        return False

    # Convert components to sets of signatures for comparison
    sigs1 = {_get_component_signature(c) for c in components1}
    sigs2 = {_get_component_signature(c) for c in components2}

    return sigs1 == sigs2


def _get_component_name(
    component: Union[CaseNumberComponent, CaseNumberComponentCreate]
) -> str:
    """Get a display name for a component"""
    if component.component_type == ComponentType.PROMPT:
        return component.prompt or "PROMPT"
    return ComponentType.get_display_name(component.component_type)


def _generate_config_name(
    components: List[Union[CaseNumberComponent, CaseNumberComponentCreate]],
    separator: str,
) -> str:
    """Generate a configuration name based on components"""
    # Sort components by ordering
    sorted_components = sorted(components, key=lambda x: x.ordering)
    # Get component names
    component_names = [_get_component_name(c) for c in sorted_components]
    # Join with separator
    return separator.join(component_names) if separator else component_names[0]


class CaseService:
    """Service for managing cases and case number generation"""

    def __init__(self, session: Annotated[AsyncSession, Depends(db_session)]):
        """Initialize the CaseService with a database session"""
        self.session = session

    def _build_case_query(self, case_id: str) -> Select:
        """Build optimized query for fetching case with all necessary relationships."""
        return (
            select(Case)
            .options(
                # Load only required base case fields
                load_only(
                    Case.id,
                    Case.case_number,
                    Case.case_version,
                    Case.status,
                    Case.latest_recieved_date,
                    Case.initial_recieved_date,
                    Case.corporate_recieved_date,
                    Case.medically_confirmed,
                    Case.primary_country_id,
                    Case.country_of_detection_id,
                    Case.locally_expedited,
                    Case.case_classification,
                    Case.previously_reported,
                ),
                # Load basic relationships with their essential fields
                joinedload(Case.client).load_only(Clients.id, Clients.name),
                # Group all case-level lookup relationships (many:1)
                joinedload(Case.previously_reported_lookup).load_only(
                    LookupValuesModel.id, LookupValuesModel.name
                ),
                joinedload(Case.primary_country).load_only(
                    LookupValuesModel.id, LookupValuesModel.name
                ),
                joinedload(Case.country_of_detection).load_only(
                    LookupValuesModel.id, LookupValuesModel.name
                ),
                joinedload(Case.locally_expedited_lookup).load_only(
                    LookupValuesModel.id, LookupValuesModel.name
                ),
                joinedload(Case.case_classification_lookup).load_only(
                    LookupValuesModel.id, LookupValuesModel.name
                ),
                # Load 1:many relationships with separate queries
                selectinload(Case.report_source).options(
                    load_only(
                        ReportSourceModel.id,
                        ReportSourceModel.type_of_report_id,
                        ReportSourceModel.report_source_id,
                    ),
                    joinedload(ReportSourceModel.type_of_report).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(ReportSourceModel.report_source).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                ),
                selectinload(Case.aer_sources).options(
                    load_only(
                        AERSourceModel.id,
                        AERSourceModel.source_id,
                        AERSourceModel.is_primary_source,
                    ),
                    joinedload(AERSourceModel.source).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                ),
                selectinload(Case.case_numbers).options(
                    load_only(
                        CaseNumbersModel.id,
                        CaseNumbersModel.safety_report_id,
                        CaseNumbersModel.authority_no,
                        CaseNumbersModel.company_no,
                        CaseNumbersModel.local_reference_number,
                        CaseNumbersModel.mah_identification,
                        CaseNumbersModel.other_reference_number,
                        CaseNumbersModel.first_sender_of_case_id,
                        CaseNumbersModel.fda_device_reference_numbers,
                    ),
                    joinedload(CaseNumbersModel.first_sender_of_case).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                ),
                selectinload(Case.link_report).options(
                    load_only(
                        LinkReportModel.id,
                        LinkReportModel.link_report_number,
                        LinkReportModel.link_aer_number,
                        LinkReportModel.reason_for_linking,
                    ),
                    joinedload(LinkReportModel.reason_for_linking_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                ),
                selectinload(Case.report_duplicate).load_only(
                    ReportDuplicateModel.id,
                    ReportDuplicateModel.duplicate_source,
                    ReportDuplicateModel.duplicate_number,
                ),
                selectinload(Case.case_report_information).options(
                    load_only(
                        CaseReportInformationModel.id,
                        CaseReportInformationModel.invalid_case,
                        CaseReportInformationModel.comment_for_invalid_case,
                        CaseReportInformationModel.comment_for_invalid_text,
                        CaseReportInformationModel.aer_lock_status,
                        CaseReportInformationModel.case_locked_by,
                        CaseReportInformationModel.locked_reason,
                        CaseReportInformationModel.additional_documents,
                        CaseReportInformationModel.reason_for_nullification,
                        CaseReportInformationModel.deletion_status,
                        CaseReportInformationModel.comment_for_deletion,
                        CaseReportInformationModel.aer_status_id,
                        CaseReportInformationModel.report_for_nullification,
                        CaseReportInformationModel.deletion_status,
                        CaseReportInformationModel.comment_for_deletion,
                    ),
                    joinedload(CaseReportInformationModel.aer_status).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(
                        CaseReportInformationModel.report_for_nullification_lookup
                    ).load_only(LookupValuesModel.id, LookupValuesModel.name),
                    joinedload(
                        CaseReportInformationModel.deletion_status_lookup
                    ).load_only(LookupValuesModel.id, LookupValuesModel.name),
                    joinedload(
                        CaseReportInformationModel.comment_for_deletion_lookup
                    ).load_only(LookupValuesModel.id, LookupValuesModel.name),
                ),
                selectinload(Case.sender_diagnosis).load_only(
                    SenderDiagnosisModel.id,
                    SenderDiagnosisModel.reported_term,
                    SenderDiagnosisModel.llt_code,
                    SenderDiagnosisModel.llt_description,
                    SenderDiagnosisModel.pt_code,
                    SenderDiagnosisModel.pt_description,
                    SenderDiagnosisModel.primary_soc_code,
                    SenderDiagnosisModel.primary_soc_description,
                    SenderDiagnosisModel.meddra_version,
                ),
                selectinload(Case.sender_comments).options(
                    load_only(
                        SenderCommentsModel.id,
                        SenderCommentsModel.comment_language,
                        SenderCommentsModel.comment_text,
                    ),
                    joinedload(SenderCommentsModel.comment_language_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                ),
                selectinload(Case.reporters).options(
                    load_only(
                        ReporterInfoModel.id,
                        ReporterInfoModel.role,
                        ReporterInfoModel.primary_reporter,
                        ReporterInfoModel.do_not_report_name,
                        ReporterInfoModel.consent_to_contact,
                        ReporterInfoModel.primary_source_req_submission,
                        ReporterInfoModel.title,
                        ReporterInfoModel.last_name,
                        ReporterInfoModel.first_name,
                        ReporterInfoModel.middle_initial,
                        ReporterInfoModel.is_health_care_professional,
                        ReporterInfoModel.is_hcp_manual,
                        ReporterInfoModel.hospital_org_name,
                        ReporterInfoModel.highest_qualification,
                        ReporterInfoModel.department,
                        ReporterInfoModel.other_health_care_professional,
                        ReporterInfoModel.address,
                        ReporterInfoModel.city,
                        ReporterInfoModel.state,
                        ReporterInfoModel.zip_code,
                        ReporterInfoModel.residence_phone,
                        ReporterInfoModel.office_phone,
                        ReporterInfoModel.fax_no,
                        ReporterInfoModel.email,
                        ReporterInfoModel.spain_state,
                        ReporterInfoModel.country,
                        ReporterInfoModel.sex,
                        ReporterInfoModel.reporter_type,
                    ),
                    joinedload(ReporterInfoModel.spain_state_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(ReporterInfoModel.country_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(ReporterInfoModel.sex_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(ReporterInfoModel.reporter_type_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                ),
                selectinload(Case.literatures).load_only(
                    CaseLiteratureModel.id,
                    CaseLiteratureModel.article_title,
                    CaseLiteratureModel.journal_title,
                    CaseLiteratureModel.publication_date,
                    CaseLiteratureModel.edition,
                    CaseLiteratureModel.literature_reference,
                    CaseLiteratureModel.doi_name,
                    CaseLiteratureModel.page_no,
                ),
                selectinload(Case.clinical_study).options(
                    load_only(
                        CaseClinicalStudyModel.id,
                        CaseClinicalStudyModel.protocol_no,
                        CaseClinicalStudyModel.eudract_no,
                        CaseClinicalStudyModel.study_identification_fda,
                        CaseClinicalStudyModel.study_identification_eudract,
                        CaseClinicalStudyModel.study_description,
                        CaseClinicalStudyModel.patient_no,
                        CaseClinicalStudyModel.treatment_arm,
                        CaseClinicalStudyModel.code_broken_id,
                        CaseClinicalStudyModel.study_type,
                        CaseClinicalStudyModel.study_phase,
                        CaseClinicalStudyModel.study_design,
                        CaseClinicalStudyModel.primary_test_compound,
                        CaseClinicalStudyModel.other_examination_details,
                        CaseClinicalStudyModel.site_no,
                        CaseClinicalStudyModel.randomization_no,
                        CaseClinicalStudyModel.center_no,
                    ),
                    selectinload(CaseClinicalStudyModel.study_registrations).options(
                        load_only(
                            CaseStudyRegistrationModel.id,
                            CaseStudyRegistrationModel.registration_number,
                            CaseStudyRegistrationModel.country,
                        ),
                        joinedload(CaseStudyRegistrationModel.country_lookup).load_only(
                            LookupValuesModel.id, LookupValuesModel.name
                        ),
                    ),
                    joinedload(CaseClinicalStudyModel.code_broken).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(CaseClinicalStudyModel.study_type_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(CaseClinicalStudyModel.study_phase_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(CaseClinicalStudyModel.study_design_lookup).load_only(
                        LookupValuesModel.id, LookupValuesModel.name
                    ),
                    joinedload(
                        CaseClinicalStudyModel.blinding_technique_lookup
                    ).load_only(LookupValuesModel.id, LookupValuesModel.name),
                ),
                selectinload(Case.laboratory_tests).load_only(
                    LaboratoryModel.id,
                    LaboratoryModel.test_date,
                    LaboratoryModel.test_name,
                    LaboratoryModel.test_result,
                    LaboratoryModel.test_result_unit_text,
                    LaboratoryModel.normal_value_high,
                    LaboratoryModel.normal_value_low,
                    LaboratoryModel.result_unstructured_data,
                    LaboratoryModel.comments,
                    LaboratoryModel.llt_code,
                    LaboratoryModel.llt_description,
                    LaboratoryModel.pt_code,
                    LaboratoryModel.pt_description,
                    LaboratoryModel.primary_soc_code,
                    LaboratoryModel.primary_soc_description,
                    LaboratoryModel.meddra_version,
                    LaboratoryModel.more_info,
                ),
            )
            .where(Case.id == case_id)
        )

    async def _check_components_exist(
        self,
        client_id: str,
        components: List[CaseNumberComponentCreate],
        separator: str | None,
    ) -> bool:
        """Check if a configuration with the same components and separator already exists"""
        # Get all configurations with their components
        configs = await self.session.scalars(
            select(CaseNumberConfiguration)
            .options(
                selectinload(CaseNumberConfiguration.components).options(
                    load_only(
                        CaseNumberComponent.id,
                        CaseNumberComponent.component_type,
                        CaseNumberComponent.size,
                        CaseNumberComponent.prompt,
                        CaseNumberComponent.ordering,
                    )
                )
            )
            .where(CaseNumberConfiguration.client_id == client_id)
        )

        # Check each configuration's components
        normalized_sep = separator or ""
        for config in configs:
            if _components_match(components, config.components) and (
                (config.separator or "") == normalized_sep
            ):
                return True

        return False

    async def _deactivate_current_active_config(self, client_id: str) -> None:
        """Deactivate the currently active configuration"""
        await self.session.execute(
            update(CaseNumberConfiguration)
            .where(
                CaseNumberConfiguration.is_active,
                CaseNumberConfiguration.client_id == client_id,
            )  # noqa: E712
            .values(is_active=False)
        )

    async def set_configuration_active(
        self, client_id: str, config_id: str
    ) -> CaseNumberConfiguration:
        """Set a configuration as active and deactivate others"""
        # Check if configuration exists
        config = await self.get_configuration(client_id, config_id)
        if not config:
            raise ConfigurationNotFoundError

        # Deactivate all configurations
        await self._deactivate_current_active_config(client_id)

        # Set the specified configuration as active
        config.is_active = True
        await self.session.flush()

        return config

    async def create_configuration(
        self, client_id: str, config: CaseNumberConfigurationCreate
    ) -> CaseNumberConfiguration:
        """Create a new case number configuration"""
        # Check for duplicate components along with separator
        if await self._check_components_exist(
            client_id, config.components, config.separator
        ):
            raise DuplicateConfigComponentsError

        # Generate configuration name
        config_name = _generate_config_name(config.components, config.separator or "")

        # Deactivate current active configuration
        await self._deactivate_current_active_config(client_id)

        # Create configuration (set as active)
        config_obj = CaseNumberConfiguration(
            client_id=client_id,
            name=config_name,
            separator=config.separator or "",  # Use empty string for single component
            is_active=True,  # New configuration is always active
        )
        self.session.add(config_obj)
        await self.session.flush()  # Generate ID for foreign key references

        # Create components
        for component in config.components:
            component_obj = CaseNumberComponent(
                config_id=config_obj.id,
                component_type=component.component_type,
                size=component.size,
                prompt=component.prompt,
                ordering=component.ordering,
            )
            self.session.add(component_obj)

        return config_obj

    async def get_active_configuration(self) -> Optional[CaseNumberConfiguration]:
        """Get the currently active configuration"""
        return await self.session.scalar(
            select(CaseNumberConfiguration)
            .options(
                selectinload(CaseNumberConfiguration.components).options(
                    load_only(
                        CaseNumberComponent.id,
                        CaseNumberComponent.component_type,
                        CaseNumberComponent.size,
                        CaseNumberComponent.prompt,
                        CaseNumberComponent.ordering,
                    )
                )
            )
            .where(CaseNumberConfiguration.is_active == True)  # noqa: E712
        )

    async def get_configuration(
        self, client_id: str, config_id: str
    ) -> Optional[CaseNumberConfiguration]:
        """Get a case number configuration by ID"""
        return await self.session.scalar(
            select(CaseNumberConfiguration)
            .options(
                selectinload(CaseNumberConfiguration.components).options(
                    load_only(
                        CaseNumberComponent.id,
                        CaseNumberComponent.component_type,
                        CaseNumberComponent.size,
                        CaseNumberComponent.prompt,
                        CaseNumberComponent.ordering,
                    )
                )
            )
            .where(
                CaseNumberConfiguration.id == config_id,
                CaseNumberConfiguration.client_id == client_id,
            )
        )

    async def list_configurations(
        self, client_id: str, is_active: Optional[bool] = None
    ) -> List[CaseNumberConfiguration]:
        """List configurations with optional active status filter.

        Args:
            is_active: If provided, filter configurations by active status

        Returns:
            List of configurations matching the filter
        """
        query = (
            select(CaseNumberConfiguration)
            .options(
                selectinload(CaseNumberConfiguration.components).options(
                    load_only(
                        CaseNumberComponent.id,
                        CaseNumberComponent.component_type,
                        CaseNumberComponent.size,
                        CaseNumberComponent.prompt,
                        CaseNumberComponent.ordering,
                    )
                )
            )
            .where(CaseNumberConfiguration.client_id == client_id)
        )

        if is_active is not None:
            query = query.where(CaseNumberConfiguration.is_active == is_active)

        query = query.order_by(CaseNumberConfiguration.created_at.desc())
        return (await self.session.scalars(query)).all()

    async def _get_sequence_component(
        self, components: List[CaseNumberComponent]
    ) -> tuple[Optional[CaseNumberComponent], Optional[ComponentType]]:
        """Get the sequence component and its type from the configuration"""
        sequence_types = {
            ComponentType.SEQUENCE_MONTH,
            ComponentType.SEQUENCE_YEAR,
            ComponentType.SEQUENCE_RUNNING,
        }

        for component in components:
            if component.component_type in sequence_types:
                return component, component.component_type

        return None, None

    async def _get_or_create_sequence_tracker(
        self, config_id: str, sequence_type: ComponentType
    ) -> CaseSequenceTracker:
        """Get or create a sequence tracker based on sequence type.

        Each configuration maintains its own sequence counter:
        - SEQUENCE_MONTH: Tracks by year_month (YYYYMM)
        - SEQUENCE_YEAR: Tracks by year (YYYY)
        - SEQUENCE_RUNNING: Tracks only by config_id
        """
        current_date = datetime.now()

        # Query existing tracker
        query = select(CaseSequenceTracker).where(
            CaseSequenceTracker.config_id == config_id
        )

        match sequence_type:
            case ComponentType.SEQUENCE_MONTH:
                # For monthly sequence, track by year and month
                year_month = current_date.strftime("%Y%m")
                year = current_date.strftime("%Y")
                query = query.where(CaseSequenceTracker.year_month == year_month)
                tracker = await self.session.scalar(query)
                if not tracker:
                    tracker = CaseSequenceTracker(
                        config_id=config_id,
                        year=year,
                        year_month=year_month,
                        current_value=0,
                    )
                    self.session.add(tracker)
                    await self.session.flush()

            case ComponentType.SEQUENCE_YEAR:
                # For yearly sequence, track by year only
                year = current_date.strftime("%Y")
                query = query.where(CaseSequenceTracker.year == year)
                tracker = await self.session.scalar(query)
                if not tracker:
                    tracker = CaseSequenceTracker(
                        config_id=config_id,
                        year=year,
                        year_month=None,  # Not needed for yearly
                        current_value=0,
                    )
                    self.session.add(tracker)
                    await self.session.flush()

            case ComponentType.SEQUENCE_RUNNING:
                # For running sequence, track only by config_id
                # Get the latest tracker for this config
                query = query.where(
                    CaseSequenceTracker.year.is_(None),
                    CaseSequenceTracker.year_month.is_(None),
                ).order_by(CaseSequenceTracker.current_value.desc())
                tracker = await self.session.scalar(query)
                if not tracker:
                    tracker = CaseSequenceTracker(
                        config_id=config_id,
                        year=None,  # Not needed for running sequence
                        year_month=None,  # Not needed for running sequence
                        current_value=0,
                    )
                    self.session.add(tracker)
                    await self.session.flush()

        if not tracker:
            self.session.add(tracker)
            await self.session.flush()
        else:
            tracker.current_value += 1

        return tracker

    async def _generate_case_number(self, config: CaseNumberConfiguration) -> str:
        """Generate a case number based on the configuration"""
        # Components are already loaded due to selectinload in get_configuration
        components = sorted(config.components, key=lambda x: x.ordering)
        parts = []
        current_date = datetime.now()
        year_month = current_date.strftime("%Y%m")

        # Get sequence component and type
        sequence_component, sequence_type = await self._get_sequence_component(
            components
        )

        for component in components:
            value = ""

            match component.component_type:
                case ComponentType.PROMPT:
                    value = component.prompt or ""
                case ComponentType.YYYYMM:
                    value = year_month
                case ComponentType.YYYY:
                    value = current_date.strftime("%Y")
                case ComponentType.YY:
                    value = current_date.strftime("%y")
                case ComponentType.YYMM:
                    value = current_date.strftime("%y%m")
                case (
                    ComponentType.SEQUENCE_MONTH
                    | ComponentType.SEQUENCE_YEAR
                    | ComponentType.SEQUENCE_RUNNING
                ):
                    if sequence_type:
                        tracker = await self._get_or_create_sequence_tracker(
                            config.id, sequence_type
                        )
                        value = str(tracker.current_value).zfill(component.size or 5)
                case ComponentType.INITIAL_UNIT:
                    # TODO: Implement based on Company Unit, we have one company unit which is set as primary company unit
                    value = "UNIT"
                case ComponentType.OWNER_UNIT:
                    # TODO: Implement later
                    value = "OWNER"

            if component.size:
                value = value[: component.size]

            parts.append(value)

        return config.separator.join(parts)

    async def update_configuration(
        self, client_id: str, config_id: str, config: CaseNumberConfigurationCreate
    ) -> CaseNumberConfiguration:
        """Update an existing case number configuration.

        Args:
            config_id: ID of the configuration to update
            config: New configuration data

        Returns:
            Updated configuration

        Raises:
            ConfigurationNotFoundError: If configuration not found
            DuplicateConfigComponentsError: If resulting config would be duplicate
            CannotModifyActiveConfigError: If trying to modify active config
        """
        # Get existing configuration with components
        existing_config = await self.get_configuration(client_id, config_id)
        if not existing_config:
            raise ConfigurationNotFoundError

        # Active configurations can be modified

        # Check for duplicate components (excluding current config)
        configs = await self.session.scalars(
            select(CaseNumberConfiguration)
            .options(
                selectinload(CaseNumberConfiguration.components).options(
                    load_only(
                        CaseNumberComponent.id,
                        CaseNumberComponent.component_type,
                        CaseNumberComponent.size,
                        CaseNumberComponent.prompt,
                        CaseNumberComponent.ordering,
                    )
                )
            )
            .where(CaseNumberConfiguration.id != config_id)
        )

        for other_config in configs:
            if _components_match(config.components, other_config.components) and (
                (config.separator or "") == (other_config.separator or "")
            ):
                raise DuplicateConfigComponentsError

        # Generate new name based on components
        new_name = _generate_config_name(config.components, config.separator or "")

        async with self.session.begin_nested():
            # Update main configuration
            existing_config.name = new_name
            existing_config.separator = config.separator or ""

            # Track existing component IDs
            existing_ids = {c.id for c in existing_config.components}
            updated_ids = set()

            # Update/create components
            for new_component in config.components:
                if hasattr(new_component, "id") and new_component.id:
                    # Update existing component
                    component = await self.session.scalar(
                        select(CaseNumberComponent).where(
                            CaseNumberComponent.id == new_component.id,
                            CaseNumberComponent.config_id == config_id,
                        )
                    )
                    if component:
                        component.component_type = new_component.component_type
                        component.size = new_component.size
                        component.prompt = new_component.prompt
                        component.ordering = new_component.ordering
                        updated_ids.add(component.id)
                else:
                    # Create new component
                    component = CaseNumberComponent(
                        config_id=config_id,
                        component_type=new_component.component_type,
                        size=new_component.size,
                        prompt=new_component.prompt,
                        ordering=new_component.ordering,
                    )
                    self.session.add(component)

            # Delete removed components
            for component_id in existing_ids - updated_ids:
                await self.session.execute(
                    delete(CaseNumberComponent).where(
                        CaseNumberComponent.id == component_id
                    )
                )

            # Handle sequence trackers if sequence type changed
            old_sequence = await self._get_sequence_component(
                existing_config.components
            )
            new_sequence = await self._get_sequence_component(
                [c for c in config.components if isinstance(c, CaseNumberComponent)]
            )

            if old_sequence[1] != new_sequence[1]:
                # Delete old sequence trackers
                await self.session.execute(
                    delete(CaseSequenceTracker).where(
                        CaseSequenceTracker.config_id == config_id
                    )
                )

            await self.session.flush()

        # Refresh configuration with updated components
        await self.session.refresh(existing_config)
        return existing_config

    async def list_case_intake_history(
        self, filters: CaseIntakeHistoryFilter, params: PaginationParams
    ) -> PaginatedResponse[CaseIntakeHistoryItem]:
        """Get paginated list of case intake history with filters.

        Args:
            filters: Filter parameters for the query

        Returns:
            Paginated list of case intake history items
        """
        # Build base query with eager loading of doc_type
        query = select(DocumentIntakeHistory).options(
            load_only(
                DocumentIntakeHistory.status,
                DocumentIntakeHistory.source,
                DocumentIntakeHistory.request_id,
                DocumentIntakeHistory.doc_type_id,
                DocumentIntakeHistory.media_id,
                DocumentIntakeHistory.error_message,
                DocumentIntakeHistory.created_at,
                DocumentIntakeHistory.intake_by,
            ),
            selectinload(DocumentIntakeHistory.doc_type).load_only(
                DocTypeModel.id, DocTypeModel.code
            ),
            selectinload(DocumentIntakeHistory.media).load_only(
                Media.id, Media.file_name, Media.file_type
            ),
        )

        # Apply filters
        filter_conditions = []

        if filters.processing_id:
            filter_conditions.append(
                DocumentIntakeHistory.request_id.ilike(f"%{filters.processing_id}%")
            )

        if filters.source:
            filter_conditions.append(DocumentIntakeHistory.source == filters.source)

        if filters.intake_by:
            filter_conditions.append(
                DocumentIntakeHistory.intake_by.ilike(f"%{filters.intake_by}%")
            )

        if filters.date_of_intake_from:
            filter_conditions.append(
                DocumentIntakeHistory.created_at >= filters.date_of_intake_from
            )

        if filters.code:
            filter_conditions.append(
                DocumentIntakeHistory.doc_type.has(code=filters.code)
            )

        if filters.status:
            filter_conditions.append(DocumentIntakeHistory.status == filters.status)

        if filter_conditions:
            query = query.where(and_(*filter_conditions))

        # Execute paginated query
        result = await paginate(self.session, query, params)

        # Convert items to response format
        response_items = []
        for item in result.items:
            response_items.append(
                CaseIntakeHistoryItem(
                    request_id=item.request_id,
                    source=item.source,
                    intake_by=item.intake_by,
                    created_at=item.created_at,
                    code=item.doc_type.code if item.doc_type else None,
                    status=item.status,
                    error_message=item.error_message,
                )
            )

        result.items = response_items

        return result

    async def _get_lookup_value_id(self, value_name: str) -> Optional[str]:
        """Get lookup value ID by name and lookup model type.

        Args:
            value_name: The name of the lookup value to find

        Returns:
            Optional[str]: The ID of the lookup value if found, None otherwise
        """
        # Get the lookup value by name (case insensitive)
        lookup_value = await self.session.scalar(
            select(LookupValuesModel)
            .options(
                load_only(
                    LookupValuesModel.id,
                    LookupValuesModel.name,
                    LookupValuesModel.is_active,
                )
            )
            .where(
                and_(
                    func.lower(LookupValuesModel.name) == func.lower(value_name),
                    LookupValuesModel.is_active,
                )
            )
        )

        return lookup_value.id if lookup_value else None

    async def _get_lookup_values_by_names(self, names: List[str]) -> dict[str, str]:
        """Get multiple lookup values by their names in a single query.

        Args:
            names: List of lookup value names to find

        Returns:
            Dictionary mapping names to their IDs
        """
        if not names:
            return {}

        # Get all lookup values in a single query
        lookup_values = await self.session.scalars(
            select(LookupValuesModel)
            .options(
                load_only(
                    LookupValuesModel.id,
                    LookupValuesModel.name,
                    LookupValuesModel.is_active,
                )
            )
            .where(
                and_(
                    func.lower(LookupValuesModel.name).in_(
                        [name.lower() for name in names]
                    ),
                    LookupValuesModel.is_active,
                )
            )
        )

        # Create a case-insensitive mapping of names to IDs
        return {value.name.lower(): value.id for value in lookup_values}

    async def _get_lookup_values_by_ids(
        self, ids: List[str]
    ) -> dict[str, LookupValuesModel]:
        """Get multiple lookup values by their IDs in a single query.

        Args:
            ids: List of lookup value IDs to find

        Returns:
            Dictionary mapping IDs to LookupValuesModel instances
        """
        if not ids:
            return {}

        # Get all lookup values in a single query
        lookup_values = await self.session.scalars(
            select(LookupValuesModel)
            .options(
                load_only(
                    LookupValuesModel.id,
                    LookupValuesModel.name,
                    LookupValuesModel.is_active,
                )
            )
            .where(and_(LookupValuesModel.id.in_(ids), LookupValuesModel.is_active))
        )

        # Create mapping of IDs to values
        return {value.id: value for value in lookup_values}

    async def _get_active_case_number_config(
        self, client_id: str
    ) -> Optional[CaseNumberConfiguration]:
        """Get the active case number configuration for a client.

        Args:
            client_id: The ID of the client

        Returns:
            Optional[CaseNumberConfiguration]: The active configuration if found, None otherwise
        """
        config = await self.session.scalar(
            select(CaseNumberConfiguration)
            .options(
                selectinload(CaseNumberConfiguration.components),
                selectinload(CaseNumberConfiguration.sequence_trackers),
            )
            .where(
                and_(
                    CaseNumberConfiguration.client_id == client_id,
                    CaseNumberConfiguration.is_active,
                )
            )
        )

        return config

    @classmethod
    async def create_case_from_extraction(
        cls,
        session: AsyncSession,
        extraction_data: dict,
        client_id: str,
        request_id: str,
        mail_date: datetime | None = None,
    ) -> Case:
        """Create case from extraction data."""
        service = cls(session=session)

        # Get active case number configuration
        config = await service._get_active_case_number_config(client_id)
        if not config:
            raise NoActiveConfigurationError(
                "No active case number configuration found"
            )

        # Generate case number
        case_number = await service._generate_case_number(config)

        # Get lookup value IDs
        primary_country_id = None
        if primary_source_country := extraction_data.get("case_details", {}).get(
            "primary_source_country"
        ):
            primary_country_id = await service._get_lookup_value_id(
                primary_source_country
            )

        # Parse dates
        latest_received_date = None
        if latest_received_str := extraction_data.get("case_details", {}).get(
            "latest_received_date"
        ):
            try:
                latest_received_date = datetime.strptime(
                    latest_received_str, DATE_ONLY_DASH
                )
            except ValueError:
                pass

        # Create case instance
        case = Case(
            id=request_id,
            client_id=client_id,
            status=CaseStatus.OPEN,
            latest_recieved_date=latest_received_date,
            initial_recieved_date=latest_received_date,  # Same as latest received date as specified
            corporate_recieved_date=mail_date,  # Derived from received date as specified
            primary_country_id=primary_country_id,
            medically_confirmed=extraction_data.get("case_details", {}).get(
                "health_care_professional_checkbox"
            ),
            case_number=case_number,
            meta_data=extraction_data,  # Store full extraction data in meta_data
        )

        # Add case to session to get its ID
        session.add(case)
        await session.flush()

        # Handle link report entries
        link_data_list = extraction_data.get("case_details", {}).get("link", [])
        if not isinstance(link_data_list, list):
            link_data_list = [link_data_list] if link_data_list else []

        for link_data in link_data_list:
            if isinstance(link_data, dict):  # Ensure we have valid data
                # Get lookup value ID for reason_for_linking
                reason_for_linking_id = None
                if link_data.get("reason_for_linking"):
                    # Query lookup value for reason_for_linking
                    reason_for_linking_lookup = await session.execute(
                        select(LookupValuesModel).where(
                            LookupValuesModel.value == link_data["reason_for_linking"],
                            LookupValuesModel.type == "reason_for_linking",
                        )
                    )
                    reason_for_linking_result = reason_for_linking_lookup.scalar()
                    if reason_for_linking_result:
                        reason_for_linking_id = reason_for_linking_result.id

                link_report = LinkReportModel(
                    case_id=case.id,
                    link_report_number=link_data.get("link_report_no"),
                    link_aer_number=link_data.get("link_aer_no"),
                    reason_for_linking=reason_for_linking_id,
                )
                session.add(link_report)
                await session.flush()

        # Get case numbers data from extraction
        case_numbers = extraction_data.get("case_details", {}).get("case_numbers", {})

        # Create case numbers entry
        case_numbers = CaseNumbersModel(
            case_id=case.id,
            authority_no=case_numbers.get("authority_no"),  # Extracted
            local_reference_number=case_numbers.get("local_reference_no"),  # Extracted
            other_reference_number=case_numbers.get("other_refernece_number"),
        )

        # Add report duplicate to session
        session.add(case_numbers)
        await session.flush()

        # Get report source data from extraction
        report_source_data = extraction_data.get("case_details", {}).get(
            "report_source", {}
        )

        # Get lookup values for report source fields
        type_of_report_id = None
        if type_of_report := report_source_data.get("type_of_report"):
            type_of_report_id = await service._get_lookup_value_id(type_of_report)

        report_source_id = None
        if report_source := report_source_data.get("report_source"):
            report_source_id = await service._get_lookup_value_id(report_source)

        # Create report source entry
        report_source = ReportSourceModel(
            case_id=case.id,
            type_of_report_id=type_of_report_id,  # Will be None if lookup value not found
            report_source_id=report_source_id,  # Will be None if lookup value not found
        )

        # Add report source to session
        session.add(report_source)
        await session.flush()

        # Get reporter information data from extraction (at root level)
        reporter_info_data = extraction_data.get("reporter_information", [])

        # Collect all reporter types first
        reporter_types = []
        for reporter_data in reporter_info_data:
            if reporter_type := reporter_data.get("reporter_type"):
                reporter_types.append(reporter_type)

        # Get all lookup values in a single query
        reporter_type_mapping = await service._get_lookup_values_by_names(
            reporter_types
        )

        # Handle multiple reporter information entries
        for reporter_data in reporter_info_data:
            reporter_type = reporter_data.get("reporter_type", "").lower()
            reporter_type_id = reporter_type_mapping.get(reporter_type)

            # Check if reporter type is in HealthCareProfessionalTypeEnums
            is_health_care_professional = False
            if reporter_type and reporter_type.upper() in [
                e.value for e in HealthCareProfessionalTypeEnums
            ]:
                is_health_care_professional = True

            # Create reporter info entry
            reporter_info = ReporterInfoModel(
                case_id=case.id,
                primary_reporter=reporter_data.get(
                    "primary_source_for_regulatory_submission", False
                ),
                consent_to_contact=reporter_data.get("consent_to_contact", False),
                title=reporter_data.get("title"),
                last_name=reporter_data.get("last_name"),  # Updated field name
                first_name=reporter_data.get("first_name"),  # Updated field name
                middle_initial=reporter_data.get(
                    "middle_name_initial"
                ),  # Updated field name
                is_health_care_professional=is_health_care_professional,  # Set based on reporter type check
                reporter_type=reporter_type_id,
                country=primary_country_id,  # Using the primary_country_id from case
            )

            # Add reporter info to session
            session.add(reporter_info)
            await session.flush()

        # Handle literature entries
        literature_data_list = extraction_data.get("literature", [])
        if not isinstance(literature_data_list, list):
            literature_data_list = (
                [literature_data_list] if literature_data_list else []
            )

        for literature_data in literature_data_list:
            if isinstance(literature_data, dict):
                # Create literature entry
                literature = CaseLiteratureModel(
                    case_id=case.id,
                    article_title=literature_data.get("article_title"),
                    journal_title=literature_data.get("journal_title"),
                    publication_date=literature_data.get("publication_date"),
                    edition=literature_data.get("edition"),
                    literature_reference=literature_data.get("literature_reference"),
                    doi_name=literature_data.get("doi_name"),
                    page_no=literature_data.get("page"),
                )
                session.add(literature)
                await session.flush()

        # Handle clinical study data
        clinical_study_data = extraction_data.get("clinical_study", {})
        if clinical_study_data:
            # Get code_broken lookup value ID if provided
            code_broken_id = None
            if code_broken := clinical_study_data.get("code_broken"):
                code_broken_id = await service._get_lookup_value_id(code_broken)

            # Create clinical study entry
            clinical_study = CaseClinicalStudyModel(
                case_id=case.id,
                protocol_no=clinical_study_data.get("protocol_number"),
                study_description=clinical_study_data.get("study_description"),
                patient_no=clinical_study_data.get("patient_no"),
                site_no=clinical_study_data.get("site_no"),
                code_broken_id=code_broken_id,
            )
            session.add(clinical_study)
            await session.flush()

            # Handle study registration data
            registration_data = clinical_study_data.get("registration", {})
            if registration_data:
                study_registration = CaseStudyRegistrationModel(
                    clinical_study_id=clinical_study.id,
                    registration_number=registration_data.get("registration_no"),
                )
                session.add(study_registration)
                await session.flush()

        # Handle laboratory tests
        laboratory_data_list = extraction_data.get("laboratory", [])

        if not isinstance(laboratory_data_list, list):
            laboratory_data_list = (
                [laboratory_data_list] if laboratory_data_list else []
            )

        for lab_data in laboratory_data_list:
            if isinstance(lab_data, dict):
                laboratory = LaboratoryModel(
                    case_id=case.id,
                    test_date=lab_data.get("test_date"),
                    test_name=lab_data.get("test_name"),
                    test_result=(
                        str(lab_data.get("test_result"))
                        if lab_data.get("test_result") is not None
                        else None
                    ),
                    test_result_unit_text=lab_data.get("result_unit_text"),
                    normal_value_high=lab_data.get("normal_value_high"),
                    normal_value_low=lab_data.get("normal_value_low"),
                    result_unstructured_data=lab_data.get("result_unstructured_data"),
                    comments=lab_data.get("comments"),
                )

                session.add(laboratory)
                await session.flush()

                # Verify the data after flush
                await session.refresh(laboratory)

        return case

    async def get_case_details(self, case_id: str) -> CaseDetailsResponse:
        """Get detailed case information including all relationships."""
        # Query case with all needed relationships

        query = self._build_case_query(case_id)
        # print(str(query.compile(compile_kwargs={"literal_binds": True})))
        case = await self.session.scalar(query)

        if not case:
            raise CaseNotFoundError

        # Create admin info response
        admin_info = AdminInfoResponse(
            client=case.client,
            case_version=case.case_version,
            status=case.status,
            latest_recieved_date=case.latest_recieved_date,
            initial_recieved_date=case.initial_recieved_date,
            corporate_recieved_date=case.corporate_recieved_date,
            medically_confirmed=case.medically_confirmed,
            primary_country=case.primary_country,
            country_of_detection=case.country_of_detection,
            locally_expedited_lookup=case.locally_expedited_lookup,
            case_classification_lookup=case.case_classification_lookup,
            previously_reported_lookup=case.previously_reported_lookup,
        )

        # Get report source if exists
        report_source = None
        if case.report_source:
            report_source = ReportSourceResponse(
                type_of_report=case.report_source.type_of_report,
                report_source=case.report_source.report_source,
                aer_sources=(
                    [
                        AERSourceResponse(
                            id=source.id,
                            is_primary_source=source.is_primary_source,
                            source=source.source,
                        )
                        for source in case.aer_sources
                    ]
                    if case.aer_sources
                    else None
                ),
            )

        # Get case numbers if exists
        case_numbers = None
        if case.case_numbers:
            case_numbers = CaseNumbersResponse(
                safety_report_id=case.case_numbers.safety_report_id,
                authority_no=case.case_numbers.authority_no,
                company_no=case.case_numbers.company_no,
                local_reference_number=case.case_numbers.local_reference_number,
                mah_identification=case.case_numbers.mah_identification,
                other_reference_number=case.case_numbers.other_reference_number,
                first_sender_of_case_id=case.case_numbers.first_sender_of_case_id,
                fda_device_reference_numbers=case.case_numbers.fda_device_reference_numbers,
                first_sender_of_case=case.case_numbers.first_sender_of_case,
            )

        # Get link report if exists
        link_report = None
        if case.link_report:
            link_report = [
                LinkReportResponse(
                    id=link.id,
                    link_report_number=link.link_report_number,
                    link_aer_number=link.link_aer_number,
                    reason_for_linking_lookup=(
                        LookupValueResponse(
                            id=link.reason_for_linking_lookup.id,
                            name=link.reason_for_linking_lookup.name,
                        )
                        if link.reason_for_linking_lookup
                        else None
                    ),
                )
                for link in case.link_report
            ]

        # Get duplicate source if exists
        report_duplicate = None
        if case.report_duplicate:
            report_duplicate = [
                ReportDuplicateResponse(
                    id=report_duplicate.id,
                    duplicate_source=report_duplicate.duplicate_source,
                    duplicate_number=report_duplicate.duplicate_number,
                )
                for report_duplicate in case.report_duplicate
            ]

        # Get case report information if exists
        case_report_information = None
        if case.case_report_information:
            info = case.case_report_information
            case_report_information = CaseReportInformationResponse(
                invalid_case=info.invalid_case,
                comment_for_invalid_case=info.comment_for_invalid_case,
                comment_for_invalid_text=info.comment_for_invalid_text,
                aer_lock_status=info.aer_lock_status,
                case_locked_by=info.case_locked_by,
                locked_reason=info.locked_reason,
                additional_documents=info.additional_documents,
                reason_for_nullification=info.reason_for_nullification,
                aer_status=info.aer_status,
                report_for_nullification_lookup=info.report_for_nullification_lookup,
                deletion_status_lookup=info.deletion_status_lookup,
                comment_for_deletion_lookup=info.comment_for_deletion_lookup,
            )

        # Get sender diagnosis if exists
        sender_diagnosis = None
        if case.sender_diagnosis:
            sender_diagnosis = [
                SenderDiagnosisResponse(
                    id=diagnosis.id,
                    reported_term=diagnosis.reported_term,
                    llt_code=diagnosis.llt_code,
                    llt_description=diagnosis.llt_description,
                    pt_code=diagnosis.pt_code,
                    pt_description=diagnosis.pt_description,
                    primary_soc_code=diagnosis.primary_soc_code,
                    primary_soc_description=diagnosis.primary_soc_description,
                    meddra_version=diagnosis.meddra_version,
                )
                for diagnosis in case.sender_diagnosis
            ]

        # Get sender comments if exists
        sender_comments = None
        if case.sender_comments:
            sender_comments = [
                SenderCommentsResponse(
                    id=comment.id,
                    comment_language=(
                        LookupValueResponse(
                            id=comment.comment_language_lookup.id,
                            name=comment.comment_language_lookup.name,
                        )
                        if comment.comment_language_lookup
                        else None
                    ),
                    comment_text=comment.comment_text,
                )
                for comment in case.sender_comments
            ]

        # Get reporter information if exists
        reporter_info = None
        if case.reporters:
            reporter_info = [
                ReporterInfoResponse(
                    id=reporter.id,
                    role=reporter.role,
                    primary_reporter=reporter.primary_reporter,
                    do_not_report_name=reporter.do_not_report_name,
                    consent_to_contact=reporter.consent_to_contact,
                    primary_source_req_submission=reporter.primary_source_req_submission,
                    title=reporter.title,
                    last_name=reporter.last_name,
                    first_name=reporter.first_name,
                    middle_initial=reporter.middle_initial,
                    is_health_care_professional=reporter.is_health_care_professional,
                    is_hcp_manual=reporter.is_hcp_manual,
                    hospital_org_name=reporter.hospital_org_name,
                    highest_qualification=reporter.highest_qualification,
                    department=reporter.department,
                    address=reporter.address,
                    city=reporter.city,
                    state=reporter.state,
                    zip_code=reporter.zip_code,
                    residence_phone=reporter.residence_phone,
                    office_phone=reporter.office_phone,
                    fax_no=reporter.fax_no,
                    email=reporter.email,
                    spain_state=reporter.spain_state_lookup,
                    country=reporter.country_lookup,
                    sex=reporter.sex_lookup,
                    reporter_type=reporter.reporter_type_lookup,
                )
                for reporter in case.reporters
            ]

        # Get literature entries if they exist
        literatures = None
        if case.literatures:
            literatures = [
                CaseLiteratureResponse(
                    id=lit.id,
                    article_title=lit.article_title,
                    journal_title=lit.journal_title,
                    publication_date=lit.publication_date,
                    edition=lit.edition,
                    literature_reference=lit.literature_reference,
                    doi_name=lit.doi_name,
                    page_no=lit.page_no,
                )
                for lit in case.literatures
            ]

        # Get clinical study if it exists
        clinical_study = None
        if case.clinical_study:
            clinical_study = CaseClinicalStudyResponse(
                id=case.clinical_study.id,
                protocol_no=case.clinical_study.protocol_no,
                eudract_no=case.clinical_study.eudract_no,
                study_identification_fda=case.clinical_study.study_identification_fda,
                study_identification_eudract=case.clinical_study.study_identification_eudract,
                study_description=case.clinical_study.study_description,
                patient_no=case.clinical_study.patient_no,
                treatment_arm=case.clinical_study.treatment_arm,
                code_broken=case.clinical_study.code_broken,
                primary_test_compound=case.clinical_study.primary_test_compound,
                other_examination_details=case.clinical_study.other_examination_details,
                site_no=case.clinical_study.site_no,
                randomization_no=case.clinical_study.randomization_no,
                center_no=case.clinical_study.center_no,
                study_type_lookup=case.clinical_study.study_type_lookup,
                study_phase_lookup=case.clinical_study.study_phase_lookup,
                study_design_lookup=case.clinical_study.study_design_lookup,
                blinding_technique_lookup=case.clinical_study.blinding_technique_lookup,
                study_registrations=(
                    [
                        CaseStudyRegistrationResponse(
                            id=reg.id,
                            registration_number=reg.registration_number,
                            country=reg.country_lookup,
                        )
                        for reg in case.clinical_study.study_registrations
                    ]
                    if case.clinical_study.study_registrations
                    else None
                ),
            )

        # Build laboratory tests response
        laboratory_tests = None
        if case.laboratory_tests:
            laboratory_tests = [
                LaboratoryResponse(
                    id=lab.id,
                    test_date=lab.test_date,
                    test_name=lab.test_name,
                    test_result=lab.test_result,
                    test_result_unit=(
                        LookupValueResponse(
                            id=lab.test_result_unit_lookup.id,
                            name=lab.test_result_unit_lookup.name,
                        )
                        if lab.test_result_unit_lookup
                        else None
                    ),
                    test_result_unit_text=lab.test_result_unit_text,
                    normal_value_high=lab.normal_value_high,
                    normal_value_low=lab.normal_value_low,
                    test_result_code=(
                        LookupValueResponse(
                            id=lab.test_result_code_lookup.id,
                            name=lab.test_result_code_lookup.name,
                        )
                        if lab.test_result_code_lookup
                        else None
                    ),
                    result_unstructured_data=lab.result_unstructured_data,
                    more_info=lab.more_info,
                    comments=lab.comments,
                    # MedDRA fields
                    llt_code=lab.llt_code,
                    llt_description=lab.llt_description,
                    pt_code=lab.pt_code,
                    pt_description=lab.pt_description,
                    primary_soc_code=lab.primary_soc_code,
                    primary_soc_description=lab.primary_soc_description,
                    meddra_version=lab.meddra_version,
                )
                for lab in case.laboratory_tests
            ]

        # Create case details
        case_details = CaseDetails(
            id=case.id,
            case_number=case.case_number,
            admin_info=admin_info,
            report_source=report_source,
            report_duplicate=report_duplicate,
            link_report=link_report,
            case_numbers=case_numbers,
            case_report_information=case_report_information,
            sender_diagnosis=sender_diagnosis,
            sender_comments=sender_comments,
        )

        return CaseDetailsResponse(
            case_details=case_details,
            reporter_info=reporter_info,
            literatures=literatures,
            clinical_study=clinical_study,
            laboratory_tests=laboratory_tests,
        )

    async def _update_admin_info(self, case: Case, admin_info: Any) -> None:
        """Update admin info section of the case."""
        if not admin_info:
            return

        update_data_dict = admin_info.model_dump(exclude_unset=True)

        # Validate lookup value IDs if provided
        lookup_fields = {
            "primary_country_id": admin_info.primary_country_id,
            "country_of_detection_id": admin_info.country_of_detection_id,
            "locally_expedited": admin_info.locally_expedited,
            "case_classification": admin_info.case_classification,
            "previously_reported": admin_info.previously_reported,
        }

        await self._validate_lookup_values(lookup_fields)

        # Update fields
        for field, value in update_data_dict.items():
            setattr(case, field, value)

    async def _update_link_report(
        self, case: Case, link_report_data: list[Any] | None
    ) -> None:
        """Update link report section of the case."""
        if not link_report_data:
            return

        # Create a map of existing link reports by ID
        existing_link_reports = {lr.id: lr for lr in case.link_report}
        received_ids = set()

        for link_report_update in link_report_data:
            update_data_dict = link_report_update.model_dump(exclude_unset=True)
            link_report_id = update_data_dict.pop("id", None)

            if reason_for_linking := update_data_dict.get("reason_for_linking"):
                reason_for_linking_lookup = await self.session.execute(
                    select(LookupValuesModel).where(
                        LookupValuesModel.id == reason_for_linking
                    )
                )
                reason_for_linking_result = reason_for_linking_lookup.scalar()
                if not reason_for_linking_result:
                    raise ValueError(
                        f"Invalid reason_for_linking lookup value: {reason_for_linking}"
                    )

            if link_report_id:
                # Update existing link report
                if link_report_id in existing_link_reports:
                    link_report = existing_link_reports[link_report_id]
                    for field, value in update_data_dict.items():
                        setattr(link_report, field, value)
                    received_ids.add(link_report_id)
            else:
                # Create new link report
                new_link_report = LinkReportModel(case_id=case.id, **update_data_dict)
                self.session.add(new_link_report)

        # Delete link reports that weren't in the request
        for link_report_id, link_report in existing_link_reports.items():
            if link_report_id not in received_ids:
                await self.session.delete(link_report)

    async def _update_sender_diagnosis(
        self, case: Case, sender_diagnosis_data: list[Any] | None
    ) -> None:
        """Update sender diagnosis section of the case."""
        if not sender_diagnosis_data:
            return

        # Create a map of existing sender diagnoses by ID
        existing_diagnoses = {sd.id: sd for sd in case.sender_diagnosis}
        received_ids = set()

        for diagnosis_update in sender_diagnosis_data:
            update_data_dict = diagnosis_update.model_dump(exclude_unset=True)
            diagnosis_id = update_data_dict.pop("id", None)

            if diagnosis_id:
                # Update existing sender diagnosis
                if diagnosis_id in existing_diagnoses:
                    diagnosis = existing_diagnoses[diagnosis_id]
                    for field, value in update_data_dict.items():
                        setattr(diagnosis, field, value)
                    received_ids.add(diagnosis_id)
            else:
                # Create new sender diagnosis
                new_diagnosis = SenderDiagnosisModel(
                    case_id=case.id, **update_data_dict
                )
                self.session.add(new_diagnosis)

        # Delete diagnoses that weren't in the request
        for diagnosis_id, diagnosis in existing_diagnoses.items():
            if diagnosis_id not in received_ids:
                await self.session.delete(diagnosis)

    async def _update_sender_comments(
        self, case: Case, sender_comments_data: list[Any] | None
    ) -> None:
        """Update sender comments section of the case."""
        if not sender_comments_data:
            return

        # Create a map of existing sender comments by ID
        existing_comments = {sc.id: sc for sc in case.sender_comments}
        received_ids = set()

        for comment_update in sender_comments_data:
            update_data_dict = comment_update.model_dump(exclude_unset=True)
            comment_id = update_data_dict.pop("id", None)

            if comment_id:
                # Update existing sender comment
                if comment_id in existing_comments:
                    comment = existing_comments[comment_id]
                    for field, value in update_data_dict.items():
                        setattr(comment, field, value)
                    received_ids.add(comment_id)
            else:
                # Create new sender comment
                new_comment = SenderCommentsModel(case_id=case.id, **update_data_dict)
                self.session.add(new_comment)

        # Delete comments that weren't in the request
        for comment_id, comment in existing_comments.items():
            if comment_id not in received_ids:
                await self.session.delete(comment)

    async def _update_report_duplicate(
        self, case: Case, report_duplicate_data: Any | None
    ) -> None:
        """Update report duplicates section of the case."""
        if not report_duplicate_data:
            return

        # Create a map of existing report duplicates by ID
        existing_report_duplicates = {rd.id: rd for rd in case.report_duplicate}
        received_ids = set()

        for report_duplicate_update in report_duplicate_data:
            update_data_dict = report_duplicate_update.model_dump(exclude_unset=True)
            report_duplicate_id = update_data_dict.pop("id", None)

            if report_duplicate_id:
                # Update existing report duplicate
                if report_duplicate_id in existing_report_duplicates:
                    report_duplicate = existing_report_duplicates[report_duplicate_id]
                    for field, value in update_data_dict.items():
                        setattr(report_duplicate, field, value)
                    received_ids.add(report_duplicate_id)
            else:
                # Create new report duplicate
                new_report_duplicate = ReportDuplicateModel(
                    case_id=case.id, **update_data_dict
                )
                self.session.add(new_report_duplicate)

        # Delete report duplicates that weren't in the request
        for report_duplicate_id, report_duplicate in existing_report_duplicates.items():
            if report_duplicate_id not in received_ids:
                await self.session.delete(report_duplicate)

    async def _update_case_numbers(
        self, case: Case, case_numbers_data: Any | None
    ) -> None:
        """Update case numbers section of the case."""
        if not case_numbers_data:
            return

        update_data_dict = case_numbers_data.model_dump(exclude_unset=True)

        # Validate first_sender_of_case_id if provided
        if first_sender_of_case_id := update_data_dict.get("first_sender_of_case_id"):
            await self._validate_lookup_values(
                {"first_sender_of_case_id": first_sender_of_case_id}
            )

        # Update case numbers fields
        if case.case_numbers:
            for field, value in update_data_dict.items():
                setattr(case.case_numbers, field, value)
        else:
            # Create new case numbers if it doesn't exist
            case_numbers = CaseNumbersModel(case_id=case.id, **update_data_dict)
            self.session.add(case_numbers)

    async def _update_case_report_information(
        self, case: Case, case_report_info_data: Any | None
    ) -> None:
        """Update case report information section of the case."""
        if not case_report_info_data:
            return

        update_data_dict = case_report_info_data.model_dump(exclude_unset=True)

        # Validate lookup value IDs if provided
        lookup_fields = {
            "aer_status_id": update_data_dict.get("aer_status_id"),
            "report_for_nullification": update_data_dict.get(
                "report_for_nullification"
            ),
            "deletion_status": update_data_dict.get("deletion_status"),
            "comment_for_deletion": update_data_dict.get("comment_for_deletion"),
        }
        # Filter out None values and validate
        lookup_fields = {k: v for k, v in lookup_fields.items() if v is not None}
        if lookup_fields:
            await self._validate_lookup_values(lookup_fields)

        # Update or create case report information
        if case.case_report_information:
            # Update existing case report information
            for field, value in update_data_dict.items():
                setattr(case.case_report_information, field, value)
        else:
            # Create new case report information if it doesn't exist
            new_report_info = CaseReportInformationModel(
                case_id=case.id, **update_data_dict
            )
            self.session.add(new_report_info)
            await self.session.flush()

    async def _update_report_source(
        self, case: Case, report_source_data: Any | None
    ) -> None:
        """Update report source section of the case."""
        if not report_source_data:
            return

        update_data_dict = report_source_data.model_dump(exclude_unset=True)

        # Handle AER sources if provided
        aer_sources = update_data_dict.pop("aer_sources", None)

        # Validate lookup value IDs if provided
        lookup_fields = {
            "type_of_report_id": update_data_dict.get("type_of_report_id"),
            "report_source_id": update_data_dict.get("report_source_id"),
        }
        # Filter out None values and validate
        lookup_fields = {k: v for k, v in lookup_fields.items() if v is not None}
        if lookup_fields:
            await self._validate_lookup_values(lookup_fields)

        # Update or create report source
        if case.report_source:
            for field, value in update_data_dict.items():
                setattr(case.report_source, field, value)
        else:
            new_report_source = ReportSourceModel(case_id=case.id, **update_data_dict)
            self.session.add(new_report_source)
            await self.session.flush()

        # Handle AER sources if provided
        if aer_sources is not None:
            # Delete existing AER sources if any
            if case.aer_sources:
                for aer_source in case.aer_sources:
                    await self.session.delete(aer_source)
                await self.session.flush()

            # Collect all source IDs and check for duplicates
            source_ids = []
            seen_source_ids = set()
            for source_data in aer_sources:
                source_data_dict = (
                    source_data
                    if isinstance(source_data, dict)
                    else source_data.model_dump()
                )
                source_id = source_data_dict.get("source_id")

                if source_id in seen_source_ids:
                    raise InvalidRequestException(messages.DUPLICATE_SOURCE_ID)

                if source_id:
                    source_ids.append(source_id)
                    seen_source_ids.add(source_id)

            # Get all lookup values in a single query
            source_mapping = await self._get_lookup_values_by_ids(source_ids)

            # Create new AER sources
            for source_data in aer_sources:
                source_data_dict = (
                    source_data
                    if isinstance(source_data, dict)
                    else source_data.model_dump()
                )
                source_id = source_data_dict["source_id"]

                if source_id not in source_mapping:
                    raise LookupValueNotFoundException(
                        f"Invalid source_id: {source_id} not found in lookup values"
                    )

                # Create new AER source
                new_source = AERSourceModel(
                    case_id=case.id,
                    source_id=source_id,
                    is_primary_source=source_data_dict.get("is_primary_source", False),
                )
                self.session.add(new_source)

            await self.session.flush()

    async def _update_reporter_info(
        self, case: Case, reporter_info_data: list[Any] | None
    ) -> None:
        """Update reporter info section of the case."""
        if not reporter_info_data:
            return

        # Create a map of existing reporters by ID
        existing_reporters = {r.id: r for r in case.reporters}
        received_ids = set()

        for reporter_update in reporter_info_data:
            update_data_dict = reporter_update.model_dump(exclude_unset=True)
            reporter_id = update_data_dict.pop("id", None)

            # Validate lookup value IDs if provided
            lookup_fields = {
                "spain_state": update_data_dict.get("spain_state"),
                "country": update_data_dict.get("country"),
                "sex": update_data_dict.get("sex"),
                "reporter_type": update_data_dict.get("reporter_type"),
            }
            # Filter out None values and validate
            lookup_fields = {k: v for k, v in lookup_fields.items() if v is not None}
            if lookup_fields:
                await self._validate_lookup_values(lookup_fields)

            if reporter_id:
                # Update existing reporter
                if reporter_id in existing_reporters:
                    reporter = existing_reporters[reporter_id]
                    for field, value in update_data_dict.items():
                        setattr(reporter, field, value)
                    received_ids.add(reporter_id)
            else:
                # Create new reporter
                new_reporter = ReporterInfoModel(case_id=case.id, **update_data_dict)
                self.session.add(new_reporter)

        # Delete reporters that weren't in the request
        for reporter_id, reporter in existing_reporters.items():
            if reporter_id not in received_ids:
                await self.session.delete(reporter)

    async def _update_literature(
        self, case: Case, literature_data: list[Any] | None
    ) -> None:
        """Update literature section of the case."""
        if (
            literature_data is None
        ):  # Check for None specifically as empty list is valid
            return

        # Create a map of existing literature entries by ID
        existing_literatures = {lit.id: lit for lit in case.literatures}
        received_ids = set()

        for literature_update in literature_data:
            update_data_dict = literature_update.model_dump(exclude_unset=True)
            literature_id = update_data_dict.pop("id", None)

            # Handle publication date if provided
            if pub_date := update_data_dict.get("publication_date"):
                if isinstance(pub_date, str):
                    try:
                        update_data_dict["publication_date"] = datetime.strptime(
                            pub_date, DATE_ONLY
                        ).date()
                    except ValueError:
                        pass

            if literature_id:
                # Update existing literature
                if literature_id in existing_literatures:
                    literature = existing_literatures[literature_id]
                    for field, value in update_data_dict.items():
                        setattr(literature, field, value)
                    received_ids.add(literature_id)
            else:
                # Create new literature entry
                new_literature = CaseLiteratureModel(
                    case_id=case.id, **update_data_dict
                )
                self.session.add(new_literature)

        # Delete literature entries that weren't in the request
        for literature_id, literature in existing_literatures.items():
            if literature_id not in received_ids:
                await self.session.delete(literature)

    async def _update_clinical_study(
        self, case: Case, clinical_study_data: Any | None
    ) -> None:
        """Update clinical study section of the case."""
        if clinical_study_data is None:
            return

        study_data = clinical_study_data.model_dump(exclude_unset=True)
        study_registrations = study_data.pop("study_registrations", None)

        # Validate code_broken_id if provided
        if code_broken_id := study_data.get("code_broken_id"):
            lookup_values = await self._get_lookup_values_by_ids([code_broken_id])
            if code_broken_id not in lookup_values:
                raise LookupValueNotFoundException(
                    "Invalid code_broken_id: Lookup value not found"
                )

        # Get existing clinical study or create new one
        clinical_study = None
        is_new_study = False
        if case.clinical_study:
            clinical_study = case.clinical_study
            # Update existing study
            for field, value in study_data.items():
                setattr(clinical_study, field, value)
        else:
            # Create new clinical study
            is_new_study = True
            clinical_study = CaseClinicalStudyModel(case_id=case.id, **study_data)
            self.session.add(clinical_study)
            await self.session.flush()

        # Handle study registrations if provided
        if study_registrations is not None and clinical_study:
            if not is_new_study:
                # For existing study, handle updates and deletions
                existing_registrations = {
                    reg.id: reg for reg in clinical_study.study_registrations
                }
                received_ids = set()

                for registration_update in study_registrations:
                    reg_data = (
                        registration_update.model_dump()
                        if hasattr(registration_update, "model_dump")
                        else registration_update
                    )
                    reg_id = reg_data.pop("id", None)

                    if reg_id:
                        # Update existing registration
                        if reg_id in existing_registrations:
                            registration = existing_registrations[reg_id]
                            for field, value in reg_data.items():
                                setattr(registration, field, value)
                            received_ids.add(reg_id)
                    else:
                        # Create new registration
                        new_registration = CaseStudyRegistrationModel(
                            clinical_study_id=clinical_study.id, **reg_data
                        )
                        self.session.add(new_registration)

                # Delete registrations that weren't in the request
                for reg_id, registration in existing_registrations.items():
                    if reg_id not in received_ids:
                        await self.session.delete(registration)
            else:
                # For new study, just create all registrations
                for registration_data in study_registrations:
                    reg_data = (
                        registration_data.model_dump()
                        if hasattr(registration_data, "model_dump")
                        else registration_data
                    )
                    reg_data.pop(
                        "id", None
                    )  # Remove id if present for new registrations
                    new_registration = CaseStudyRegistrationModel(
                        clinical_study_id=clinical_study.id, **reg_data
                    )
                    self.session.add(new_registration)

            await self.session.flush()

    async def _update_laboratory_tests(
        self, case: Case, laboratory_tests_data: list[Any] | None
    ) -> None:
        """Update laboratory tests section of the case."""
        if not laboratory_tests_data:
            return

        # Create a map of existing laboratory tests by ID
        existing_tests = {test.id: test for test in case.laboratory_tests}
        received_ids = set()

        for test_update in laboratory_tests_data:
            update_data_dict = test_update.model_dump(exclude_unset=True)
            test_id = update_data_dict.pop("id", None)

            # Validate lookup value IDs if provided
            lookup_fields = {
                "test_result_unit": update_data_dict.get("test_result_unit"),
                "test_result_code": update_data_dict.get("test_result_code"),
            }
            # Filter out None values and validate
            lookup_fields = {k: v for k, v in lookup_fields.items() if v is not None}
            if lookup_fields:
                await self._validate_lookup_values(lookup_fields)

            if test_id:
                # Update existing laboratory test
                if test_id in existing_tests:
                    test = existing_tests[test_id]
                    for field, value in update_data_dict.items():
                        setattr(test, field, value)
                    received_ids.add(test_id)
            else:
                # Create new laboratory test
                new_test = LaboratoryModel(case_id=case.id, **update_data_dict)
                self.session.add(new_test)

        # Delete laboratory tests that weren't in the request
        for test_id, test in existing_tests.items():
            if test_id not in received_ids:
                await self.session.delete(test)

    async def update_case_details(
        self, case_id: str, update_data: CaseDetailsUpdate
    ) -> SuccessResponse:
        """Update case details."""
        # First check if case exists
        case = await self.session.scalar(self._build_case_query(case_id))

        if not case:
            raise CaseNotFoundError

        # Handle admin info updates
        if update_data.case_details and update_data.case_details.admin_info:
            await self._update_admin_info(case, update_data.case_details.admin_info)

        # Handle link report updates
        if update_data.case_details and update_data.case_details.link_report:
            await self._update_link_report(case, update_data.case_details.link_report)

        # Handle sender diagnosis updates
        if update_data.case_details and update_data.case_details.sender_diagnosis:
            await self._update_sender_diagnosis(
                case, update_data.case_details.sender_diagnosis
            )

        # Handle sender comments updates
        if update_data.case_details and update_data.case_details.sender_comments:
            await self._update_sender_comments(
                case, update_data.case_details.sender_comments
            )

        # Handle duplicate source updates
        if update_data.case_details and update_data.case_details.report_duplicate:
            await self._update_report_duplicate(
                case, update_data.case_details.report_duplicate
            )

        # Handle report duplicate updates
        if update_data.case_details and update_data.case_details.case_numbers:
            await self._update_case_numbers(case, update_data.case_details.case_numbers)

        # Handle case report information updates
        if (
            update_data.case_details
            and update_data.case_details.case_report_information
        ):
            await self._update_case_report_information(
                case, update_data.case_details.case_report_information
            )

        # Handle report source updates
        if update_data.case_details and update_data.case_details.report_source:
            await self._update_report_source(
                case, update_data.case_details.report_source
            )

        # Handle reporter info updates
        if update_data.reporter_info:
            await self._update_reporter_info(case, update_data.reporter_info)

        # Handle literature updates
        if update_data.literatures is not None:
            await self._update_literature(case, update_data.literatures)

        # Handle clinical study updates
        if update_data.clinical_study is not None:
            await self._update_clinical_study(case, update_data.clinical_study)

        # Handle laboratory tests updates
        if update_data.laboratory_tests is not None:
            await self._update_laboratory_tests(case, update_data.laboratory_tests)

        await self.session.flush()
        reason = update_data.reason
        if reason:
            logger.info(f"Case {case_id} updated with reason: {reason}")
        return SuccessResponse(message=CASE_DETAILS_UPDATED_SUCCESSFULLY)

    async def _validate_lookup_values(
        self, lookup_fields: dict[str, Optional[str]]
    ) -> None:
        """Validate that lookup values exist in the database.

        Args:
            lookup_fields: Dictionary of field names and their values to validate

        Raises:
            LookupValueNotFoundException: If any lookup value doesn't exist
        """
        for field_name, field_value in lookup_fields.items():
            if field_value is not None:
                # Check if lookup value exists
                lookup_value = await self.session.scalar(
                    select(LookupValuesModel).where(
                        and_(
                            LookupValuesModel.id == field_value,
                            LookupValuesModel.is_active,
                        )
                    )
                )

                if not lookup_value:
                    raise LookupValueNotFoundException

    async def list_cases(
        self, filters: CaseListFilter, params: PaginationParams
    ) -> Page[CaseListItem]:
        """Get paginated list of cases with filters.

        Args:
            filters: Filter parameters for the query

        Returns:
            Paginated list of cases
        """
        # Build base query with case_report_information relationship
        query = select(Case).options(
            load_only(
                Case.id,
                Case.case_number,
                Case.case_version,
                Case.initial_recieved_date,
                Case.latest_recieved_date,
                Case.status,
                Case.client_id,
                Case.created_at,
                Case.updated_at,
            ),
            selectinload(Case.case_report_information).load_only(
                CaseReportInformationModel.aer_lock_status,
                CaseReportInformationModel.case_locked_by,
                CaseReportInformationModel.locked_reason,
            ),
            selectinload(Case.client).load_only(Clients.id, Clients.name),
        )

        # Apply filters
        filter_conditions = []

        if filters.case_number:
            filter_conditions.append(Case.case_number.ilike(f"%{filters.case_number}%"))

        if filters.status:
            filter_conditions.append(Case.status == filters.status)

        if filters.ird_from:
            filter_conditions.append(Case.initial_recieved_date >= filters.ird_from)

        if filters.ird_to:
            filter_conditions.append(Case.initial_recieved_date <= filters.ird_to)

        if filters.lrd_from:
            filter_conditions.append(Case.latest_recieved_date >= filters.lrd_from)

        if filters.lrd_to:
            filter_conditions.append(Case.latest_recieved_date <= filters.lrd_to)

        if filter_conditions:
            query = query.where(and_(*filter_conditions))

        # Execute paginated query using fastapi_pagination
        result = await paginate(self.session, query, params)

        # Convert items to response format
        response_items = []
        for case in result.items:
            response_items.append(
                CaseListItem(
                    id=case.id,
                    case_number=case.case_number,
                    version=case.case_version,
                    status=case.status,
                    ird=case.initial_recieved_date,
                    lrd=case.latest_recieved_date,
                    locked=(
                        case.case_report_information.aer_lock_status
                        if case.case_report_information
                        else False
                    ),
                    assigned_user=None,  # Not implemented yet
                    seriousness=None,  # Not implemented yet
                )
            )

        # Update page items with response models
        result.items = response_items

        return result

    async def upload_file_to_s3(self, file: UploadFile) -> str:
        """
        Uploads the given file to S3 and returns the S3 object key (or URL if you prefer).
        Implement your boto3 logic here.
        """
        try:
            # Example shape you'll implement:
            key = f"uploads/{ULID()}-{os.path.basename(file.filename)}"
            s3_client.put_object(
                Bucket=settings.AWS_S3_BUCKET,
                Key=key,
                Body=file.file,  # file.file is a file-like object
                ContentType=file.content_type or "application/octet-stream",
            )
            return key
        except Exception as e:
            logger.error(f"Error uploading file to S3: {e}", exc_info=True)
            raise e
