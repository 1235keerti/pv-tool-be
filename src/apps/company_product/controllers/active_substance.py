"""Controller for Active Substance."""

import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Body, Depends, Path, Query, Request, status
from fastapi_pagination import Page, Params

from apps.company_product.constants import ActiveSubstanceMessage, ActiveSubstanceSortBy
from apps.company_product.schemas.request import (
    CreateActiveSubstanceRequest,
    UpdateActiveSubstanceRequest,
)
from apps.company_product.schemas.response import (
    ActiveSubstanceBaseResponse,
    ActiveSubstanceStatusResponse,
)
from apps.company_product.services.active_substance import ActiveSubstanceService
from apps.system_audit_trial.constants import AuditLogModule
from apps.system_audit_trial.services import SystemAuditTrialService
from apps.users.utils import current_user, permission_required
from constants.messages import STATUS_CHANGED_REASON
from core.utils.schema import BaseResponse

router = APIRouter(prefix="/active-substances", tags=["Active Substances"])

logger = logging.getLogger(__name__)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=BaseResponse,
    name="Create Active Substance",
    description="Create a new active substance",
    operation_id="create-active-substance",
    dependencies=[Depends(permission_required(["settings"], ["active-substance"]))],
)
async def create_active_substance(
    request: Request,
    body: Annotated[CreateActiveSubstanceRequest, Body()],
    service: Annotated[ActiveSubstanceService, Depends()],
    user: Annotated[tuple[dict, str], Depends(current_user)],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse:
    """
    Create a new active substance.

    Args:
        ingredient_name (str): The active substance's ingredient name
        term_id (str): The active substance's term ID
        term_version_date_number (str): The active substance's term version date number
        strength_value (str): The active substance's strength value
        strength_unit_id (str): The active substance's strength unit ID

    Returns:
        BaseResponse[CreateActiveSubstanceResponse]: The created active substance

    Raises:
        InvalidStrengthUnitError: If the strength unit is invalid
        DuplicateCombinationError: If a duplicate active substance exists
    """
    result = await service.create_active_substance(
        ingredient_name=body.ingredient_name,
        term_id=body.term_id,
        term_version_date_number=body.term_version_date_number,
        strength_value=body.strength_value,
        strength_unit_id=body.strength_unit_id,
        client_id=user.get("client_id"),
        user_id=user.get("user").id,
    )

    # Create audit trail
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=result.id,
            session_record_name=result.slug,
            module_name=AuditLogModule.ACTIVE_SUBSTANCE,
            old_data=None,
            new_data=body.model_dump(),
            reason="New active substance created",
            record_name=f"{result.slug}",
        )
    except Exception as e:
        logger.error(
            f"Failed to create audit trail for active substance creation: {str(e)}"
        )

    return BaseResponse(
        data={"message": ActiveSubstanceMessage.ACTIVE_SUBSTANCE_CREATED}
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[Page[ActiveSubstanceBaseResponse]],
    name="Get Active Substances",
    description="Get paginated list of active substances with optional filters",
    operation_id="get-active-substances",
    dependencies=[Depends(permission_required(["settings"], ["active-substance"]))],
)
async def get_active_substances(
    params: Annotated[Params, Depends()],
    is_active: Annotated[
        Optional[bool], Query(description="Filter by active status")
    ] = None,
    ingredient_name: Annotated[
        Optional[str], Query(description="Filter by ingredient name")
    ] = None,
    term_id: Annotated[Optional[str], Query(description="Filter by term ID")] = None,
    term_version_date_number: Annotated[
        Optional[str], Query(description="Filter by term version date number")
    ] = None,
    strength_value: Annotated[
        Optional[str], Query(description="Filter by strength value")
    ] = None,
    strength_unit_id: Annotated[
        Optional[str], Query(description="Filter by strength unit ID")
    ] = None,
    order_by: Annotated[
        Optional[ActiveSubstanceSortBy], Query(description="Order by field")
    ] = None,
    service: Annotated[ActiveSubstanceService, Depends()] = None,
    user: Annotated[tuple[dict, str], Depends(current_user)] = None,
) -> BaseResponse[Page[ActiveSubstanceBaseResponse]]:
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
        service: ActiveSubstanceService instance

    Returns:
        Paginated list of active substances
    """
    result = await service.get_active_substances(
        params=params,
        is_active=is_active,
        ingredient_name=ingredient_name,
        term_id=term_id,
        term_version_date_number=term_version_date_number,
        strength_value=strength_value,
        strength_unit_id=strength_unit_id,
        order_by=order_by,
        client_id=user.get("client_id"),
    )

    return BaseResponse(data=result)


@router.get(
    "/{active_substance_id}",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[ActiveSubstanceBaseResponse],
    name="Get Active Substance by ID",
    description="Get an active substance by its ID",
    operation_id="get-active-substance-by-id",
    dependencies=[Depends(permission_required(["settings"], ["active-substance"]))],
)
async def get_active_substance_by_id(
    active_substance_id: Annotated[str, Path(description="The active substance's ID")],
    service: Annotated[ActiveSubstanceService, Depends()] = None,
    user: Annotated[tuple[dict, str], Depends(current_user)] = None,
) -> BaseResponse[ActiveSubstanceBaseResponse]:
    """
    Get an active substance by ID.

    Args:
        active_substance_id: The active substance's ID
        service: ActiveSubstanceService instance

    Returns:
        The active substance details

    Raises:
        ActiveSubstanceNotFoundError: If the active substance is not found
    """
    result = await service.get_active_substance_by_id(
        active_substance_id, client_id=user.get("client_id")
    )

    return BaseResponse(data=result)


@router.put(
    "/{active_substance_id}",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse,
    name="Update Active Substance",
    description="Update an existing active substance",
    operation_id="update-active-substance",
    dependencies=[Depends(permission_required(["settings"], ["active-substance"]))],
)
async def update_active_substance(
    request: Request,
    active_substance_id: Annotated[str, Path(description="The active substance's ID")],
    body: Annotated[UpdateActiveSubstanceRequest, Body()],
    service: Annotated[ActiveSubstanceService, Depends()] = None,
    user: Annotated[tuple[dict, str], Depends(current_user)] = None,
    audit_service: Annotated[SystemAuditTrialService, Depends()] = None,
) -> BaseResponse:
    """
    Update an existing active substance.

    Args:
        active_substance_id: The active substance's ID
        body: Update data
        service: ActiveSubstanceService instance
        user: Current user
        audit_service: SystemAuditTrialService instance

    Returns:
        The updated active substance

    Raises:
        ActiveSubstanceNotFoundError: If the active substance is not found
        InvalidStrengthUnitError: If the strength unit is invalid
        DuplicateCombinationError: If a duplicate would be created
    """
    # Get old data for audit trail
    old_data = None
    try:
        old_substance = await service.get_active_substance_by_id(
            active_substance_id, client_id=user.get("client_id")
        )
        old_data = {
            "ingredient_name": old_substance.ingredient_name,
            "term_id": old_substance.term_id,
            "term_version_date_number": old_substance.term_version_date_number,
            "strength_value": old_substance.strength_value,
            "strength_unit_id": old_substance.strength_unit.id,
        }
    except Exception as e:
        logger.warning(f"Could not get old data for audit trail: {str(e)}")

    # Update the active substance
    result = await service.update_active_substance(
        active_substance_id=active_substance_id,
        ingredient_name=body.ingredient_name,
        term_id=body.term_id,
        term_version_date_number=body.term_version_date_number,
        strength_value=body.strength_value,
        strength_unit_id=body.strength_unit_id,
        client_id=user.get("client_id"),
        user_id=user.get("user").id,
    )

    # Create audit trail
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=active_substance_id,
            session_record_name=result.slug,
            module_name=AuditLogModule.ACTIVE_SUBSTANCE,
            old_data=old_data,
            new_data=body.model_dump(exclude={"reason"}),
            reason=body.reason,
            record_name=result.slug,
        )
    except Exception as e:
        logger.error(
            f"Failed to create audit trail for active substance update: {str(e)}"
        )

    return BaseResponse(
        data={"message": ActiveSubstanceMessage.ACTIVE_SUBSTANCE_UPDATED}
    )


@router.patch(
    "/{active_substance_id}/status",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[ActiveSubstanceStatusResponse],
    name="Update Active Substance Status",
    description="Update the active status of an active substance",
    operation_id="update-active-substance-status",
    dependencies=[Depends(permission_required(["settings"], ["active-substance"]))],
)
async def update_active_substance_status(
    request: Request,
    active_substance_id: Annotated[str, Path(description="The active substance's ID")],
    service: Annotated[ActiveSubstanceService, Depends()] = None,
    user: Annotated[tuple[dict, str], Depends(current_user)] = None,
    audit_service: Annotated[SystemAuditTrialService, Depends()] = None,
) -> BaseResponse[ActiveSubstanceStatusResponse]:
    """
    Update the active status of an active substance.

    Args:
        active_substance_id: The active substance's ID
        service: ActiveSubstanceService instance
        user: Current user
        audit_service: SystemAuditTrialService instance

    Returns:
        The updated active substance

    Raises:
        ActiveSubstanceNotFoundError: If the active substance is not found
    """
    # Get existing active substance data for audit comparison
    existing_active_substance = await service.get_active_substance_by_id(
        active_substance_id, client_id=user.get("client_id")
    )
    old_data = {
        "is_active": "Active" if existing_active_substance.is_active else "Inactive"
    }

    result = await service.update_active_substance_status(
        active_substance_id=active_substance_id, user_id=user.get("user").id
    )

    # Create audit trail for user status change (with error handling)
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=active_substance_id,
            session_record_name=existing_active_substance.slug,
            module_name=AuditLogModule.ACTIVE_SUBSTANCE,
            old_data=old_data,
            new_data={
                "is_active": (
                    "Inactive" if existing_active_substance.is_active else "Active"
                )
            },
            reason=STATUS_CHANGED_REASON,
            record_name=existing_active_substance.slug,
        )
    except Exception as e:
        # Log the audit trail error but don't fail the main operation
        logger.error(f"Failed to create audit trail for user status change: {str(e)}")

    return BaseResponse(data=result)
