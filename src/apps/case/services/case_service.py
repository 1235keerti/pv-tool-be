from datetime import datetime
from typing import Annotated, List, Optional, Union

from fastapi import Depends
from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from apps.case.constants.messages import CASE_DETAILS_UPDATED_SUCCESSFULLY
from apps.case.exceptions import (
    CaseNotFoundError,
    ConfigurationNotFoundError,
    DuplicateCaseNumberError,
    DuplicateConfigComponentsError,
    LookupValueNotFoundException,
    NoActiveConfigurationError,
)
from apps.case.models.case import (
    Case,
    CaseNumberComponent,
    CaseNumberConfiguration,
    CaseReportInformationModel,
    CaseSequenceTracker,
    DuplicateSourceModel,
    LinkReportModel,
    ReportDuplicateModel,
    ReportSourceModel,
    SenderCommentsModel,
    SenderDiagnosisModel,
)
from apps.case.schemas.request import (
    CaseCreate,
    CaseDetailsUpdate,
    CaseIntakeHistoryFilter,
    CaseNumberComponentCreate,
    CaseNumberConfigurationCreate,
)
from apps.case.schemas.response import (
    AdminInfoResponse,
    CaseDetailsResponse,
    CaseIntakeHistoryItem,
    CaseReportInformationResponse,
    DuplicateSourceResponse,
    LinkReportResponse,
    ReportDuplicateResponse,
    ReportSourceResponse,
    SenderCommentsResponse,
    SenderDiagnosisResponse,
)
from apps.case.types.component_types import ComponentType
from apps.clients.models.clients import Clients
from apps.document_intake.models.document_intake import DocumentIntakeHistory
from apps.master_modules.models.setup import LookupValuesModel
from apps.meddra.model.meddra import MeddraTermModel
from core.db import db_session
from core.utils.pagination import (
    PaginatedResponse,
    PaginationParams,
    PaginationQueryBuilder,
)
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

    async def create_case(self, case_data: CaseCreate) -> Case:
        """Create a new case with generated case number"""

        # Get active configuration
        config = await self.get_active_configuration()
        if not config:
            raise NoActiveConfigurationError

        # Generate case number
        case_number = await self._generate_case_number(config)

        # Check if case number already exists
        existing_case = await self.get_case_by_number(case_number)
        if existing_case:
            raise DuplicateCaseNumberError

        # Create case
        case = Case(
            case_number=case_number, config_id=config.id, meta_data=case_data.meta_data
        )
        self.session.add(case)
        await self.session.flush()

        return case

    async def get_case(self, case_number: str) -> Optional[Case]:
        """Get a case by ID"""
        response = await self.session.execute(
            select(Case)
            .options(selectinload(Case.config))
            .where(Case.case_number == case_number)
        )
        return response.scalar_one_or_none()

    async def get_case_by_number(self, case_number: str) -> Optional[Case]:
        """Get a case by case number"""
        response = await self.session.execute(
            select(Case)
            .options(selectinload(Case.config))
            .where(Case.case_number == case_number)
        )
        return response.scalar_one_or_none()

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
        self, filters: CaseIntakeHistoryFilter
    ) -> PaginatedResponse[CaseIntakeHistoryItem]:
        """Get paginated list of case intake history with filters.

        Args:
            filters: Filter parameters for the query

        Returns:
            Paginated list of case intake history items
        """
        # Build base query with eager loading of doc_type
        query = select(DocumentIntakeHistory).options(
            selectinload(DocumentIntakeHistory.doc_type)
        )

        # Create query builder
        builder = PaginationQueryBuilder(query, self.session)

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
            builder._query = builder._query.where(and_(*filter_conditions))

        # Create pagination params
        pagination_params = PaginationParams(page=filters.page, size=filters.page_size)

        # Execute paginated query
        result = await builder.paginate(pagination_params)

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

        # Return paginated response
        return PaginatedResponse.create(
            items=response_items, total=result.total, params=pagination_params
        )

    async def _get_lookup_value_id(self, value_name: str) -> Optional[str]:
        """Get lookup value ID by name and lookup model type.

        Args:
            value_name: The name of the lookup value to find

        Returns:
            Optional[str]: The ID of the lookup value if found, None otherwise
        """
        # Get the lookup value by name (case insensitive)
        lookup_value = await self.session.scalar(
            select(LookupValuesModel).where(
                and_(
                    func.lower(LookupValuesModel.name) == func.lower(value_name),
                    LookupValuesModel.is_active,
                )
            )
        )

        return lookup_value.id if lookup_value else None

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
        mail_date: datetime | None = None,
    ) -> Case:
        """Create a case from extraction data."""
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
                    latest_received_str, "%d-%m-%Y"
                )
            except ValueError:
                pass

        # Create case instance
        case = Case(
            case_version="0.0",  # Default as specified
            status="",  # Empty as specified
            client_id=client_id,
            lastest_recieved_date=latest_received_date,
            initial_recieved_date=latest_received_date,  # Same as latest received date as specified
            corporate_recieved_date=mail_date,  # Derived from received date as specified
            primary_country_id=primary_country_id,
            country_of_detection_id=None,  # None for now as specified
            locally_expedited=None,  # None for now as specified
            medically_confirmed=extraction_data.get("case_details", {}).get(
                "health_care_professional_checkbox"
            ),
            case_classification=None,  # None for now as specified
            case_number=case_number,
            config_id=config.id,
            meta_data=extraction_data,  # Store full extraction data in meta_data
        )

        # Add case to session to get its ID
        session.add(case)
        await session.flush()

        # Get case numbers data from extraction
        case_numbers = extraction_data.get("case_details", {}).get("case_numbers", {})

        # Create report duplicate entry
        report_duplicate = ReportDuplicateModel(
            case_id=case.id,
            previously_reported=False,  # Not extracted, default False
            safety_report_id=None,  # Not extracted
            authority_no=case_numbers.get("authority_no"),  # Extracted
            company_no=None,  # Not extracted
            local_reference_number=case_numbers.get("local_reference_no"),  # Extracted
            mah_identification=None,  # Not extracted
            other_reference_number=case_numbers.get(
                "other_refernece_number"
            ),  # Extracted (note the typo in extraction field)
            first_sender_of_case_id=None,  # Not extracted
            fda_device_reference_numbers=None,  # Not extracted
        )

        # Add report duplicate to session
        session.add(report_duplicate)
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

        return case

    async def get_case_details(self, case_id: str) -> CaseDetailsResponse:
        """Get detailed case information including all relationships."""
        # Query case with all needed relationships
        case = await self.session.scalar(
            select(Case)
            .options(
                # Load basic relationships with their essential fields
                selectinload(Case.client).options(load_only(Clients.id, Clients.name)),
                # Group all case-level lookup relationships
                selectinload(Case.primary_country).options(
                    load_only(LookupValuesModel.id, LookupValuesModel.name)
                ),
                selectinload(Case.country_of_detection).options(
                    load_only(LookupValuesModel.id, LookupValuesModel.name)
                ),
                selectinload(Case.locally_expedited_lookup).options(
                    load_only(LookupValuesModel.id, LookupValuesModel.name)
                ),
                selectinload(Case.case_classification_lookup).options(
                    load_only(LookupValuesModel.id, LookupValuesModel.name)
                ),
                # Load report source with its lookups in a single query
                selectinload(Case.report_source).options(
                    selectinload(ReportSourceModel.type_of_report).options(
                        load_only(LookupValuesModel.id, LookupValuesModel.name)
                    ),
                    selectinload(ReportSourceModel.report_source).options(
                        load_only(LookupValuesModel.id, LookupValuesModel.name)
                    ),
                ),
                # Load report duplicate with its lookup in a single query
                selectinload(Case.report_duplicate).options(
                    selectinload(ReportDuplicateModel.first_sender_of_case).options(
                        load_only(LookupValuesModel.id, LookupValuesModel.name)
                    )
                ),
                # Load simple relationships with specific fields
                selectinload(Case.link_report).options(
                    load_only(
                        LinkReportModel.id,
                        LinkReportModel.link_report_number,
                        LinkReportModel.link_aer_number,
                        LinkReportModel.reason_for_linking,
                    )
                ),
                selectinload(Case.duplicate_source).options(
                    load_only(
                        DuplicateSourceModel.id,
                        DuplicateSourceModel.duplicate_source,
                        DuplicateSourceModel.duplicate_number,
                    )
                ),
                # Load case report information with all its lookups in a single query
                selectinload(Case.case_report_information).options(
                    selectinload(CaseReportInformationModel.aer_status).options(
                        load_only(LookupValuesModel.id, LookupValuesModel.name)
                    ),
                    selectinload(
                        CaseReportInformationModel.report_for_nullification_lookup
                    ).options(load_only(LookupValuesModel.id, LookupValuesModel.name)),
                    selectinload(
                        CaseReportInformationModel.deletion_status_lookup
                    ).options(load_only(LookupValuesModel.id, LookupValuesModel.name)),
                    selectinload(
                        CaseReportInformationModel.comment_for_deletion_lookup
                    ).options(load_only(LookupValuesModel.id, LookupValuesModel.name)),
                ),
                # Load sender diagnosis with meddra terms in a single query
                selectinload(Case.sender_diagnosis).options(
                    selectinload(SenderDiagnosisModel.meddra_term).options(
                        load_only(
                            MeddraTermModel.id,
                            MeddraTermModel.llt_code,
                            MeddraTermModel.pt_code,
                            MeddraTermModel.primary_soc_code,
                            MeddraTermModel.meddra_version,
                        )
                    )
                ),
                # Load sender comments with specific fields
                selectinload(Case.sender_comments).options(
                    load_only(
                        SenderCommentsModel.id,
                        SenderCommentsModel.comment_language,
                        SenderCommentsModel.comment_text,
                    )
                ),
            )
            .where(Case.id == case_id)
        )

        if not case:
            raise CaseNotFoundError

        # Create admin info response
        admin_info = AdminInfoResponse(
            client=case.client,
            case_version=case.case_version,
            status=case.status,
            lastest_recieved_date=case.lastest_recieved_date,
            initial_recieved_date=case.initial_recieved_date,
            corporate_recieved_date=case.corporate_recieved_date,
            medically_confirmed=case.medically_confirmed,
            primary_country=case.primary_country,
            country_of_detection=case.country_of_detection,
            locally_expedited_lookup=case.locally_expedited_lookup,
            case_classification_lookup=case.case_classification_lookup,
        )

        # Get report source if exists
        report_source = None
        if case.report_source:
            report_source = ReportSourceResponse(
                type_of_report=case.report_source[0].type_of_report,
                report_source=case.report_source[0].report_source,
            )

        # Get report duplicate if exists
        report_duplicate = None
        if case.report_duplicate:
            report_duplicate = ReportDuplicateResponse(
                previously_reported=case.report_duplicate[0].previously_reported,
                safety_report_id=case.report_duplicate[0].safety_report_id,
                authority_no=case.report_duplicate[0].authority_no,
                company_no=case.report_duplicate[0].company_no,
                local_reference_number=case.report_duplicate[0].local_reference_number,
                mah_identification=case.report_duplicate[0].mah_identification,
                other_reference_number=case.report_duplicate[0].other_reference_number,
                first_sender_of_case_id=case.report_duplicate[
                    0
                ].first_sender_of_case_id,
                fda_device_reference_numbers=case.report_duplicate[
                    0
                ].fda_device_reference_numbers,
                first_sender_of_case=case.report_duplicate[0].first_sender_of_case,
            )

        # Get link report if exists
        link_report = None
        if case.link_report:
            link_report = [
                LinkReportResponse(
                    id=link.id,
                    link_report_number=link.link_report_number,
                    link_aer_number=link.link_aer_number,
                    reason_for_linking=link.reason_for_linking,
                )
                for link in case.link_report
            ]

        # Get duplicate source if exists
        duplicate_source = None
        if case.duplicate_source:
            duplicate_source = [
                DuplicateSourceResponse(
                    duplicate_source=duplicate.duplicate_source,
                    duplicate_number=duplicate.duplicate_number,
                )
                for duplicate in case.duplicate_source
            ]

        # Get case report information if exists
        case_report_information = None
        if case.case_report_information:
            info = case.case_report_information[0]
            case_report_information = CaseReportInformationResponse(
                invalid_case=info.invalid_case,
                comment_for_invalid_case=info.comment_for_invalid_case,
                comment_for_invalid_text=info.comment_for_invalid_text,
                aer_lock_status=info.aer_lock_status,
                case_locked_by=info.case_locked_by,
                locked_reason=info.locked_reason,
                additional_documents=info.additional_documents,
                reason_for_nullification=info.reason_for_nullification,
                deletion_status=info.deletion_status,
                comment_for_deletion=info.comment_for_deletion,
                aer_status=info.aer_status,
                report_for_nullification_lookup=info.report_for_nullification_lookup,
                deletion_status_lookup=info.deletion_status_lookup,
            )

        # Get sender diagnosis if exists
        sender_diagnosis = None
        if case.sender_diagnosis:
            sender_diagnosis = [
                SenderDiagnosisResponse(
                    id=diagnosis.id,
                    reported_term=diagnosis.reported_term,
                    meddra_term_id=diagnosis.meddra_term_id,
                    meddra_term=diagnosis.meddra_term,
                )
                for diagnosis in case.sender_diagnosis
            ]

        # Get sender comments if exists
        sender_comments = None
        if case.sender_comments:
            sender_comments = [
                SenderCommentsResponse(
                    id=comment.id,
                    comment_language=comment.comment_language,
                    comment_text=comment.comment_text,
                )
                for comment in case.sender_comments
            ]

        # Create final response
        return CaseDetailsResponse(
            id=case.id,
            case_number=case.case_number,
            admin_info=admin_info,
            report_source=report_source,
            report_duplicate=report_duplicate,
            link_report=link_report,
            duplicate_source=duplicate_source,
            case_report_information=case_report_information,
            sender_diagnosis=sender_diagnosis,
            sender_comments=sender_comments,
        )

    async def update_case_details(
        self, case_id: str, update_data: CaseDetailsUpdate
    ) -> SuccessResponse:
        """Update case details."""
        # First check if case exists
        case = await self.session.scalar(
            select(Case)
            .options(
                # Load all relationships for updating
                selectinload(Case.report_source),
                selectinload(Case.report_duplicate),
                selectinload(Case.link_report),
                selectinload(Case.duplicate_source),
                selectinload(Case.case_report_information),
                selectinload(Case.sender_diagnosis),
                selectinload(Case.sender_comments),
            )
            .where(Case.id == case_id)
        )

        if not case:
            raise CaseNotFoundError

        # Handle admin info updates
        if update_data.case_details.admin_info:
            admin_info = update_data.case_details.admin_info
            update_data_dict = admin_info.model_dump(exclude_unset=True)

            # Validate lookup value IDs if provided
            lookup_fields = {
                "primary_country_id": admin_info.primary_country_id,
                "country_of_detection_id": admin_info.country_of_detection_id,
                "locally_expedited": admin_info.locally_expedited,
                "case_classification": admin_info.case_classification,
            }

            await self._validate_lookup_values(lookup_fields)

            # Update fields
            for field, value in update_data_dict.items():
                setattr(case, field, value)

        # Handle link report updates
        if update_data.case_details.link_report:
            # Create a map of existing link reports by ID
            existing_link_reports = {lr.id: lr for lr in case.link_report}
            received_ids = set()

            for link_report_update in update_data.case_details.link_report:
                update_data_dict = link_report_update.model_dump(exclude_unset=True)
                link_report_id = update_data_dict.pop("id", None)

                if link_report_id:
                    # Update existing link report
                    if link_report_id in existing_link_reports:
                        link_report = existing_link_reports[link_report_id]
                        for field, value in update_data_dict.items():
                            setattr(link_report, field, value)
                        received_ids.add(link_report_id)
                else:
                    # Create new link report
                    new_link_report = LinkReportModel(
                        case_id=case.id, **update_data_dict
                    )
                    self.session.add(new_link_report)

            # Delete link reports that weren't in the request
            for link_report_id, link_report in existing_link_reports.items():
                if link_report_id not in received_ids:
                    await self.session.delete(link_report)

        # Handle sender diagnosis updates
        if update_data.case_details.sender_diagnosis:
            # Create a map of existing sender diagnoses by ID
            existing_diagnoses = {sd.id: sd for sd in case.sender_diagnosis}
            received_ids = set()

            for diagnosis_update in update_data.case_details.sender_diagnosis:
                update_data_dict = diagnosis_update.model_dump(exclude_unset=True)
                diagnosis_id = update_data_dict.pop("id", None)

                # Find matching MedDRA term if codes are provided
                meddra_fields = {
                    "llt_code": update_data_dict.pop("llt_code", None),
                    "pt_code": update_data_dict.pop("pt_code", None),
                    "primary_soc_code": update_data_dict.pop("primary_soc_code", None),
                    "meddra_version": update_data_dict.pop("meddra_version", None),
                }

                # Only search for MedDRA term if at least one code is provided
                if any(meddra_fields.values()):
                    # Build query conditions for provided fields
                    conditions = [
                        getattr(MeddraTermModel, field) == value
                        for field, value in meddra_fields.items()
                        if value is not None
                    ]

                    # Find matching MedDRA term
                    meddra_term = await self.session.scalar(
                        select(MeddraTermModel).where(and_(*conditions))
                    )

                    if not meddra_term:
                        raise ValueError(
                            "No matching MedDRA term found for the provided codes"
                        )

                    # Use the found MedDRA term's ID
                    update_data_dict["meddra_term_id"] = meddra_term.id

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

        # Handle sender comments updates
        if update_data.case_details.sender_comments:
            # Create a map of existing sender comments by ID
            existing_comments = {sc.id: sc for sc in case.sender_comments}
            received_ids = set()

            for comment_update in update_data.case_details.sender_comments:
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
                    new_comment = SenderCommentsModel(
                        case_id=case.id, **update_data_dict
                    )
                    self.session.add(new_comment)

            # Delete comments that weren't in the request
            for comment_id, comment in existing_comments.items():
                if comment_id not in received_ids:
                    await self.session.delete(comment)

        # Handle duplicate source updates
        if update_data.case_details.duplicate_source:
            # Create a map of existing duplicate sources by ID
            existing_duplicate_sources = {ds.id: ds for ds in case.duplicate_source}
            received_ids = set()

            for duplicate_source_update in update_data.case_details.duplicate_source:
                update_data_dict = duplicate_source_update.model_dump(
                    exclude_unset=True
                )
                duplicate_source_id = update_data_dict.pop("id", None)

                if duplicate_source_id:
                    # Update existing duplicate source
                    if duplicate_source_id in existing_duplicate_sources:
                        duplicate_source = existing_duplicate_sources[
                            duplicate_source_id
                        ]
                        for field, value in update_data_dict.items():
                            setattr(duplicate_source, field, value)
                        received_ids.add(duplicate_source_id)
                else:
                    # Create new duplicate source
                    new_duplicate_source = DuplicateSourceModel(
                        case_id=case.id, **update_data_dict
                    )
                    self.session.add(new_duplicate_source)

            # Delete duplicate sources that weren't in the request
            for (
                duplicate_source_id,
                duplicate_source,
            ) in existing_duplicate_sources.items():
                if duplicate_source_id not in received_ids:
                    await self.session.delete(duplicate_source)

        # Handle report duplicate updates
        if update_data.case_details.report_duplicate:
            update_data_dict = update_data.case_details.report_duplicate.model_dump(
                exclude_unset=True
            )

            # Validate first_sender_of_case_id if provided
            if first_sender_of_case_id := update_data_dict.get(
                "first_sender_of_case_id"
            ):
                await self._validate_lookup_values(
                    {"first_sender_of_case_id": first_sender_of_case_id}
                )

            # Update report duplicate fields
            if case.report_duplicate:
                for field, value in update_data_dict.items():
                    setattr(case.report_duplicate, field, value)
            else:
                # Create new report duplicate if it doesn't exist
                report_duplicate = ReportDuplicateModel(
                    case_id=case.id, **update_data_dict
                )
                self.session.add(report_duplicate)

        # Handle case report information updates
        if update_data.case_details.case_report_information:
            update_data_dict = (
                update_data.case_details.case_report_information.model_dump(
                    exclude_unset=True
                )
            )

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

            # Get the first case report information or None
            case_report_info = next(iter(case.case_report_information), None)

            if case_report_info:
                # Update existing case report information
                for field, value in update_data_dict.items():
                    setattr(case_report_info, field, value)
            else:
                # Create new case report information if it doesn't exist
                new_report_info = CaseReportInformationModel(
                    case_id=case.id, **update_data_dict
                )
                self.session.add(new_report_info)

        # Handle report source updates
        if update_data.case_details.report_source:
            update_data_dict = update_data.case_details.report_source.model_dump(
                exclude_unset=True
            )

            # Validate lookup value IDs if provided
            lookup_fields = {
                "type_of_report_id": update_data_dict.get("type_of_report_id"),
                "report_source_id": update_data_dict.get("report_source_id"),
            }
            # Filter out None values and validate
            lookup_fields = {k: v for k, v in lookup_fields.items() if v is not None}
            if lookup_fields:
                await self._validate_lookup_values(lookup_fields)

            # Get the first report source or None
            report_source = next(iter(case.report_source), None)

            if report_source:
                # Update existing report source
                for field, value in update_data_dict.items():
                    setattr(report_source, field, value)
            else:
                # Create new report source if it doesn't exist
                new_report_source = ReportSourceModel(
                    case_id=case.id, **update_data_dict
                )
                self.session.add(new_report_source)

        await self.session.flush()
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
                    raise LookupValueNotFoundException(
                        f"Invalid {field_name}: Lookup value not found"
                    )
