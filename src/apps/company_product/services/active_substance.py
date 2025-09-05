"""Services for Active Substance."""

import re
from typing import Annotated, Optional

from fastapi import Depends
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from apps.clients.models.clients import Clients
from apps.company_product.constants import ActiveSubstanceMessage, ActiveSubstanceSortBy
from apps.company_product.exceptions import (
    ActiveSubstanceNotFoundError,
    InvalidStrengthUnitError,
)
from apps.company_product.exceptions.active_substance import DuplicateCombinationError
from apps.company_product.models.active_substance import ActiveSubstance
from apps.company_product.schemas.response import (
    ActiveSubstanceBaseResponse,
    ActiveSubstanceStatusResponse,
    ActiveSubstanceUnitResponse,
)
from apps.master_modules.models.setup import LookupValuesModel
from core.db import db_session
from core.utils.pagination import PaginationParams


class ActiveSubstanceService:
    """Service for handling active substance operations."""

    def __init__(self, session: Annotated[AsyncSession, Depends(db_session)]) -> None:
        """
        Initialize ActiveSubstanceService with database session.

        Args:
            session: Database session for active substance operations
        """
        self.session = session

    async def _validate_strength_unit(self, strength_unit_id: str) -> None:
        """
        Validate that the strength unit exists and is active.

        Args:
            strength_unit_id: The strength unit ID to validate

        Raises:
            InvalidStrengthUnitError: If the strength unit is invalid
        """
        strength_unit = await self.session.scalar(
            select(LookupValuesModel).where(
                and_(
                    LookupValuesModel.id == strength_unit_id,
                    LookupValuesModel.is_active,
                )
            )
        )
        if not strength_unit:
            raise InvalidStrengthUnitError()
        return strength_unit

    async def _check_duplicate_active_substance(
        self, ingredient_name: str, term_id: str, strength_value: str
    ) -> None:
        """
        Check if an active substance with the same combination already exists.

        Args:
            ingredient_name: The ingredient name to check
            term_id: The term ID to check
            strength_value: The strength value to check

        Raises:
            DuplicateCombinationError: If a duplicate is found
        """
        query = (
            select(ActiveSubstance)
            .options(
                load_only(ActiveSubstance.ingredient_name),
                load_only(ActiveSubstance.term_id),
                load_only(ActiveSubstance.strength_value),
                load_only(ActiveSubstance.is_active),
            )
            .where(
                and_(
                    ActiveSubstance.ingredient_name == ingredient_name,
                    ActiveSubstance.term_id == term_id,
                    ActiveSubstance.strength_value == strength_value,
                    ActiveSubstance.is_active,
                )
            )
        )

        existing = await self.session.scalar(query)
        if existing:
            raise DuplicateCombinationError()

    async def _generate_active_substance_unique_slug(
        self,
        ingredient_name: str,
        term_id: str,
        strength_value: str,
        strength_unit_value: str,
        client_id: str,
    ) -> str:
        """
        Generate a unique slug for the active substance.

        Args:
            ingredient_name: The ingredient name
            term_id: The term ID
            strength_value: The strength value
            strength_unit_value: The strength unit value
            client_id: The client ID
        Returns:
            A unique slug
        """

        client_code = await self.session.scalar(
            select(Clients.code).where(Clients.id == client_id)
        )

        # Create base slug
        slug_parts = [
            re.sub(r"[^a-zA-Z0-9]", "-", ingredient_name.lower()),
            re.sub(r"[^a-zA-Z0-9]", "-", term_id.lower()),
            re.sub(r"[^a-zA-Z0-9]", "-", strength_value.lower()),
            re.sub(r"[^a-zA-Z0-9]", "-", strength_unit_value.lower()),
            re.sub(r"[^a-zA-Z0-9]", "-", client_code.lower()),
        ]
        base_slug = "-".join(slug_parts)

        query = select(ActiveSubstance).where(ActiveSubstance.slug == base_slug)
        existing = await self.session.scalar(query)
        if not existing:
            return base_slug

        raise DuplicateCombinationError()

    async def create_active_substance(
        self,
        ingredient_name: str,
        term_id: str,
        term_version_date_number: str,
        strength_value: str,
        strength_unit_id: str,
        client_id: str,
        user_id: str = None,
    ) -> ActiveSubstance:
        """
        Create a new active substance.

        Args:
            ingredient_name: The active substance's ingredient name
            term_id: The active substance's term ID
            term_version_date_number: The active substance's term version date number
            strength_value: The active substance's strength value
            strength_unit_id: The active substance's strength unit ID
            client_id: The active substance's client ID
            user_id: ID of the user creating the active substance

        Returns:
            The created ActiveSubstance object

        Raises:
            InvalidStrengthUnitError: If the strength unit is invalid
            DuplicateCombinationError: If a duplicate active substance exists
        """
        # Validate strength unit
        strength_unit = await self._validate_strength_unit(strength_unit_id)
        strength_unit_value = strength_unit.name

        # Check for duplicates
        # # Commented by kamyab for fix bug fix related to duplicate value
        # await self._check_duplicate_active_substance(
        #     ingredient_name, term_id, strength_value
        # )

        # Generate slug
        slug = await self._generate_active_substance_unique_slug(
            ingredient_name, term_id, strength_value, strength_unit_value, client_id
        )

        # Create active substance
        active_substance = ActiveSubstance(
            ingredient_name=ingredient_name,
            term_id=term_id,
            term_version_date_number=term_version_date_number,
            strength_value=strength_value,
            strength_unit_id=strength_unit_id,
            slug=slug,
            client_id=client_id,
            created_by=user_id,
            updated_by=user_id,
        )

        self.session.add(active_substance)
        await self.session.flush()
        await self.session.refresh(active_substance)

        return active_substance

    async def get_active_substance_by_id(
        self, active_substance_id: str, client_id: Optional[str] = None
    ) -> ActiveSubstanceBaseResponse:
        """
        Get an active substance by ID.

        Args:
            active_substance_id: The active substance's ID
            client_id: The active substance's client ID
        Returns:
            The ActiveSubstance object

        Raises:
            ActiveSubstanceNotFoundError: If the active substance is not found
        """
        active_substance = await self.session.scalar(
            select(ActiveSubstance)
            .options(selectinload(ActiveSubstance.strength_unit))
            .where(
                and_(
                    ActiveSubstance.id == active_substance_id,
                    ActiveSubstance.client_id == client_id,
                )
            )
        )

        if not active_substance:
            raise ActiveSubstanceNotFoundError()

        return ActiveSubstanceBaseResponse(
            id=active_substance.id,
            ingredient_name=active_substance.ingredient_name,
            term_id=active_substance.term_id,
            term_version_date_number=active_substance.term_version_date_number,
            strength_value=active_substance.strength_value,
            strength_unit=ActiveSubstanceUnitResponse(
                id=active_substance.strength_unit.id,
                name=active_substance.strength_unit.name,
            ),
            slug=active_substance.slug,
            is_active=active_substance.is_active,
        )

    async def get_active_substances(
        self,
        params: PaginationParams,
        is_active: Optional[bool] = None,
        ingredient_name: Optional[str] = None,
        term_id: Optional[str] = None,
        term_version_date_number: Optional[str] = None,
        strength_value: Optional[str] = None,
        strength_unit_id: Optional[str] = None,
        client_id: Optional[str] = None,
        order_by: Optional[ActiveSubstanceSortBy] = None,
    ) -> Page[ActiveSubstance]:
        """
        Get paginated list of active substances with optional filters.

        Args:
            params: Pagination parameters
            is_active: Filter by active status
            ingredient_name: Filter by ingredient name
            term_id: Filter by term ID
            term_version_date_number: Filter by term version date number
            strength_value: Filter by strength value
            strength_unit_id: Filter by strength unit ID
            order_by: Order by field
            client_id: Filter by client ID
        Returns:
            Paginated list of ActiveSubstance objects
        """
        query = select(ActiveSubstance).options(
            selectinload(ActiveSubstance.strength_unit)
        )

        # Apply filters
        if is_active is not None:
            query = query.where(ActiveSubstance.is_active == is_active)
        if ingredient_name:
            query = query.where(
                ActiveSubstance.ingredient_name.ilike(f"%{ingredient_name}%")
            )
        if term_id:
            query = query.where(ActiveSubstance.term_id.ilike(f"%{term_id}%"))
        if term_version_date_number:
            query = query.where(
                ActiveSubstance.term_version_date_number.ilike(
                    f"%{term_version_date_number}%"
                )
            )
        if strength_value:
            query = query.where(
                ActiveSubstance.strength_value.ilike(f"%{strength_value}%")
            )
        if strength_unit_id:
            query = query.where(
                ActiveSubstance.strength_unit_id.ilike(f"%{strength_unit_id}%")
            )
        if client_id:
            query = query.where(ActiveSubstance.client_id == client_id)

        sort_options = {
            ActiveSubstanceSortBy.INGREDIENT_NAME_DESC: ActiveSubstance.ingredient_name.desc(),
            ActiveSubstanceSortBy.INGREDIENT_NAME_ASC: ActiveSubstance.ingredient_name.asc(),
            ActiveSubstanceSortBy.TERM_ID_DESC: ActiveSubstance.term_id.desc(),
            ActiveSubstanceSortBy.TERM_ID_ASC: ActiveSubstance.term_id.asc(),
            ActiveSubstanceSortBy.STRENGTH_VALUE_DESC: ActiveSubstance.strength_value.desc(),
            ActiveSubstanceSortBy.STRENGTH_VALUE_ASC: ActiveSubstance.strength_value.asc(),
            ActiveSubstanceSortBy.CREATED_AT_DESC: ActiveSubstance.created_at.desc(),
            ActiveSubstanceSortBy.CREATED_AT_ASC: ActiveSubstance.created_at.asc(),
        }

        sort_order = sort_options.get(order_by, ActiveSubstance.created_at.desc())
        query = query.order_by(sort_order)

        page = await paginate(self.session, query, params)

        # Convert to response models
        response_items = []
        for item in page.items:
            response_item = ActiveSubstanceBaseResponse(
                id=item.id,
                ingredient_name=item.ingredient_name,
                term_id=item.term_id,
                term_version_date_number=item.term_version_date_number,
                strength_value=item.strength_value,
                strength_unit=ActiveSubstanceUnitResponse(
                    id=item.strength_unit.id, name=item.strength_unit.name
                ),
                slug=item.slug,
                is_active=item.is_active,
            )
            response_items.append(response_item)

        page.items = response_items

        return page

    async def update_active_substance(
        self,
        active_substance_id: str,
        ingredient_name: Optional[str] = None,
        term_id: Optional[str] = None,
        term_version_date_number: Optional[str] = None,
        strength_value: Optional[str] = None,
        strength_unit_id: Optional[str] = None,
        client_id: Optional[str] = None,
        user_id: str = None,
    ) -> ActiveSubstance:
        """
        Update an active substance.

        Args:
            active_substance_id: The active substance's ID
            ingredient_name: New ingredient name (optional)
            term_id: New term ID (optional)
            term_version_date_number: New term version date number (optional)
            strength_value: New strength value (optional)
            strength_unit_id: New strength unit ID (optional)
            client_id: The active substance's client ID
            user_id: ID of the user updating the active substance

        Returns:
            The updated ActiveSubstance object

        Raises:
            ActiveSubstanceNotFoundError: If the active substance is not found
            InvalidStrengthUnitError: If the strength unit is invalid
            DuplicateCombinationError: If a duplicate active substance would be created
        """
        active_substance = await self.session.scalar(
            select(ActiveSubstance)
            .options(selectinload(ActiveSubstance.strength_unit))
            .where(ActiveSubstance.id == active_substance_id)
        )
        if not active_substance:
            raise ActiveSubstanceNotFoundError()

        # Get current values for comparison
        current_data = {
            "ingredient_name": active_substance.ingredient_name,
            "term_id": active_substance.term_id,
            "term_version_date_number": active_substance.term_version_date_number,
            "strength_value": active_substance.strength_value,
            "strength_unit_id": active_substance.strength_unit_id,
            "client_id": active_substance.client_id,
        }

        incoming_data = {
            "ingredient_name": ingredient_name or current_data["ingredient_name"],
            "term_id": term_id or current_data["term_id"],
            "term_version_date_number": term_version_date_number
            or current_data["term_version_date_number"],
            "strength_value": strength_value or current_data["strength_value"],
            "strength_unit_id": strength_unit_id or current_data["strength_unit_id"],
            "client_id": client_id or current_data["client_id"],
        }

        # If nothing changed, skip DB update but log audit info
        if current_data == incoming_data:
            print(
                f"[AuditLog] ActiveSubstance '{active_substance_id}' updated with same data by user '{user_id}'"
            )
            # Add Audit log with reason field
            return active_substance

        # Validate strength unit if being updated
        if strength_unit_id:
            strength_unit = await self._validate_strength_unit(strength_unit_id)
            strength_unit_value = strength_unit.name

        # Check for duplicates if any of the unique fields are being updated
        # Commented by kamyab for fix bug fix related to duplicate value
        # if any([ingredient_name, term_id, strength_value]):
        # new_ingredient_name = ingredient_name or active_substance.ingredient_name
        # new_term_id = term_id or active_substance.term_id
        # new_strength_value = strength_value or active_substance.strength_value

        # await self._check_duplicate_active_substance(
        #     new_ingredient_name, new_term_id, new_strength_value
        # )

        # Update fields
        if ingredient_name is not None:
            active_substance.ingredient_name = ingredient_name
        if term_id is not None:
            active_substance.term_id = term_id
        if term_version_date_number is not None:
            active_substance.term_version_date_number = term_version_date_number
        if strength_value is not None:
            active_substance.strength_value = strength_value
        if strength_unit_id is not None:
            active_substance.strength_unit_id = strength_unit_id

        # Regenerate slug if any of the slug components changed
        if any([ingredient_name, term_id, strength_value]):
            active_substance.slug = await self._generate_active_substance_unique_slug(
                active_substance.ingredient_name,
                active_substance.term_id,
                active_substance.strength_value,
                strength_unit_value,
                client_id,
            )

        active_substance.client_id = client_id
        active_substance.updated_by = user_id

        await self.session.flush()
        await self.session.refresh(active_substance)

        return active_substance

    async def update_active_substance_status(
        self, active_substance_id: str, user_id: str = None
    ) -> ActiveSubstanceStatusResponse:
        """
        Update the active status of an active substance.

        Args:
            active_substance_id: The active substance's ID
            user_id: ID of the user updating the status

        Returns:
            The updated ActiveSubstance object

        Raises:
            ActiveSubstanceNotFoundError: If the active substance is not found
        """
        active_substance = await self.session.scalar(
            select(ActiveSubstance)
            .options(selectinload(ActiveSubstance.strength_unit))
            .where(ActiveSubstance.id == active_substance_id)
        )
        if not active_substance:
            raise ActiveSubstanceNotFoundError()

        if active_substance.is_active:
            active_substance.is_active = False
        else:
            active_substance.is_active = True

        active_substance.updated_by = user_id

        await self.session.flush()
        await self.session.refresh(active_substance)

        return ActiveSubstanceStatusResponse(
            id=active_substance.id,
            is_active=active_substance.is_active,
            message=ActiveSubstanceMessage.ACTIVE_SUBSTANCE_STATUS_UPDATED,
        )
