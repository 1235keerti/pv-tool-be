"""This module contains controllers for role management.

It provides API endpoints for creating, updating, deleting, and retrieving roles.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query, Request, status
from fastapi_pagination import Page, Params
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from apps.roles.constants import RolesSortBy
from apps.roles.models.roles import RoleModulePermissionLink, Roles
from apps.roles.schemas import BaseRoleResponse, CreateRoleRequest, UpdateRoleRequest
from apps.roles.schemas.response import RoleResponse, RoleStatusResponse
from apps.roles.services import RoleService
from apps.system_audit_trial.constants import AuditLogModule
from apps.system_audit_trial.services import SystemAuditTrialService
from apps.users.models.user import Users
from apps.users.utils import current_user, permission_required
from constants.messages import STATUS_CHANGED_REASON
from core.utils.schema import BaseResponse

router = APIRouter(prefix="/roles", tags=["Roles"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    name="Create role",
    description="Create a new role",
    operation_id="create-role",
    dependencies=[Depends(permission_required(["roles"], ["role-management"]))],
)
async def create_role(
    request: Request,
    body: Annotated[CreateRoleRequest, Body()],
    service: Annotated[RoleService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse[BaseRoleResponse]:
    """
    Create a new role.

    Args:
      - name (str): The name of the role (e.g., "Manager", "Editor").
      - module_permissions (list[ModulePermissionAssignment] | None):
            Optional list of module-permission assignments specifying what actions this role can perform.
      - description (str | None): Optional description for the role.
      - role_metadata (dict[str, Any] | None): Optional metadata for the role.

    Returns:
      - BaseResponse[BaseRoleResponse]: A response wrapper containing the newly created role's information.

    Raises:
      - RoleAlreadyExistsError: If a role with the same name already exists.
    """

    role = await service.create_role(
        **body.model_dump(),
        client_id=user.get("client_id"),
        user_id=user.get("user").id,
    )

    # Create audit trail for role creation (with error handling)
    try:
        # Get the created role with all relationships loaded
        stmt = (
            select(Roles)
            .options(
                selectinload(Roles.role_module_permission_links).selectinload(
                    RoleModulePermissionLink.module
                ),
                selectinload(Roles.role_module_permission_links).selectinload(
                    RoleModulePermissionLink.permission
                ),
            )
            .filter_by(id=role.id)
        )
        result = await service.session.execute(stmt)
        role_data = result.scalars().first()

        new_data = {
            "name": role_data.name,
            "description": role_data.description,
            "modules": {},
        }

        if role_data.role_module_permission_links:
            for mp in role_data.role_module_permission_links:
                if mp.module and mp.permission:
                    module_name = mp.module.name
                    if module_name not in new_data["modules"]:
                        new_data["modules"][module_name] = []
                    new_data["modules"][module_name].append(mp.permission.name)

        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=role.id,
            session_record_name=role.name,
            module_name=AuditLogModule.ROLE,
            old_data=None,
            new_data=new_data,
            reason="New role created",
            record_name=role.name,
        )

    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.error(f"Failed to create audit trail for role creation: {str(e)}")

    return BaseResponse(data=role)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    name="Get all roles",
    description="Get all roles",
    operation_id="get-all-roles",
    # dependencies=[Depends(permission_required(["roles"], ["role-management"]))],
)
async def get_all_roles(
    service: Annotated[RoleService, Depends()],
    page_params: Annotated[Params, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
    sortby: Annotated[RolesSortBy | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
) -> BaseResponse[Page[BaseRoleResponse]]:
    """
    Retrieve a paginated list of all roles with optional filtering and sorting.

    Args:
      - page_params (Params): Pagination parameters, including page number and size.
      - sortby (RolesSortBy | None): Optional sorting criteria (e.g., by name or created date).
      - name (str | None): Optional filter to return roles that match the given name or partial name.

    Returns:
      - BaseResponse[Page[BaseRoleResponse]]: A paginated response containing the list of roles.

    Raises:
      - RoleNotFoundError: If the role with the given key is not found.
    """
    return BaseResponse(
        data=await service.get_all_roles(
            page_params, sortby, name=search, client_id=user.get("client_id")
        )
    )


@router.get(
    "/{role_id}",
    status_code=status.HTTP_200_OK,
    name="Get role by id",
    description="Get role by id",
    operation_id="get-role-by-key",
    dependencies=[Depends(permission_required(["roles"], ["role-management"]))],
)
async def get_role_by_id(
    role_id: Annotated[str, Path()],
    service: Annotated[RoleService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
) -> BaseResponse[RoleResponse]:
    """
    Retrieve a role by its key.

    Args:
      - role_id (str): The unique identifier of the role (can be a numeric ID or a string slug).

    Returns:
      - BaseResponse[RoleResponse]: The role's details wrapped in a base response format.

    Raises:
      - RoleNotFoundError: If the role with the given key is not found.
    """

    return BaseResponse(data=await service.get_role_by_id(role_id=role_id))


@router.put(
    "/{role_id}",
    status_code=status.HTTP_200_OK,
    name="Update role",
    description="Update role",
    operation_id="update-role",
    dependencies=[Depends(permission_required(["roles"], ["role-management"]))],
)
async def update_role(
    request: Request,
    role_id: Annotated[str, Path()],
    body: Annotated[UpdateRoleRequest, Body()],
    service: Annotated[RoleService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse[RoleResponse]:
    """
    Update a role by its key.

    Args:
      - role_id (str): The unique identifier of the role (can be a numeric ID or a string slug).
      - name (str): Optional  The name of the role (e.g., "Manager", "Editor").
      - module_permissions (list[ModulePermissionAssignment] | None):
            Optional list of module-permission assignments specifying what actions this role can perform.
      - description (str | None): Optional description for the role.
      - role_metadata (dict[str, Any] | None): Optional metadata for the role.

    Returns:
      - BaseResponse[RoleResponse]: The updated role details wrapped in a standardized response.

    Raises:
      - RoleNotFoundError: If the role with the given key is not found.
      - RoleAlreadyExistsError: If a role with the same name already exists.
      - RoleLockedError: If attempting to update a locked role (e.g., Super Admin).

    """
    # Get existing role data for audit comparison
    stmt = (
        select(Roles)
        .options(
            selectinload(Roles.role_module_permission_links).selectinload(
                RoleModulePermissionLink.module
            ),
            selectinload(Roles.role_module_permission_links).selectinload(
                RoleModulePermissionLink.permission
            ),
        )
        .filter_by(id=role_id)
    )
    result = await service.session.execute(stmt)
    role_data = result.scalars().first()

    old_data = {
        "name": role_data.name,
        "description": role_data.description,
        "modules": {},
    }

    if role_data.role_module_permission_links:
        for mp in role_data.role_module_permission_links:
            if mp.module and mp.permission:
                module_name = mp.module.name
                if module_name not in old_data["modules"]:
                    old_data["modules"][module_name] = []
                old_data["modules"][module_name].append(mp.permission.name)

    role = await service.update_role(
        role_id=role_id,
        **body.model_dump(),
        client_id=user.get("client_id"),
        user_id=user.get("user").id,
    )

    # Create audit trail for role update (with error handling)
    async with service.session.begin_nested():
        try:
            # Get the updated role with all relationships loaded AFTER the update operation
            stmt = (
                select(Roles)
                .options(
                    selectinload(Roles.role_module_permission_links).selectinload(
                        RoleModulePermissionLink.module
                    ),
                    selectinload(Roles.role_module_permission_links).selectinload(
                        RoleModulePermissionLink.permission
                    ),
                )
                .filter_by(id=role_id)
            )
            result = await service.session.execute(stmt)
            updated_role_data = result.scalars().first()

            new_data = {
                "name": updated_role_data.name,
                "description": updated_role_data.description,
                "modules": {},
            }

            if updated_role_data.role_module_permission_links:
                for mp in updated_role_data.role_module_permission_links:
                    if mp.module and mp.permission:
                        module_name = mp.module.name
                        if module_name not in new_data["modules"]:
                            new_data["modules"][module_name] = []
                        new_data["modules"][module_name].append(mp.permission.name)

            await audit_service.create_audit_trail(
                request=request,
                from_user_id=user.get("user").id,
                record_id=role_id,
                session_record_name=role_data.name,
                module_name=AuditLogModule.ROLE,
                old_data=old_data,
                new_data=new_data,
                reason=body.reason,
                record_name=role_data.name,
            )

        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to create audit trail for role update: {str(e)}")

        return BaseResponse(data=role)


@router.patch(
    "/{role_id}/status",
    name="Make role active/Inactive",
    description="Make role active/Inactive",
    operation_id="change-role-status",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(permission_required(["roles"], ["role-management"]))],
)
async def change_role_status(
    request: Request,
    user: Annotated[tuple[Users, str], Depends(current_user)],
    role_id: Annotated[str, Path()],
    service: Annotated[RoleService, Depends()],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse[RoleStatusResponse]:
    """
    Toggles the active status of a role by their ID.

    Args:
        - role_id (str): The ID of the role whose status is to be changed.

    Returns:
        - BaseResponse[RoleStatusResponse]: A response indicating
        the role's updated status.

    Raises:
        - RoleNotFoundError: If no role with the provided ID is found.
        - RoleLockedError: If attempting to change status of a locked role (e.g., Super Admin).

    """

    # Get existing role data for audit comparison
    existing_role = await service.get_role_by_id(role_id=role_id)
    if existing_role:
        old_data = {"is_active": "Active" if existing_role.is_active else "Inactive"}
        record_name = existing_role.name
    else:
        old_data = {}
        record_name = ""

    # Change role status
    result = await service.change_role_status(
        role_id=role_id, current_user_id=user.get("user").id
    )

    # Create audit trail for role status change (with error handling)
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=role_id,
            session_record_name=record_name,
            module_name=AuditLogModule.ROLE,
            old_data=old_data,
            new_data={"is_active": "InActive" if existing_role.is_active else "Active"},
            reason=STATUS_CHANGED_REASON,
            record_name=record_name,
        )
    except Exception as e:
        # Log the audit trail error but don't fail the main operation
        logger = logging.getLogger(__name__)
        logger.error(f"Failed to create audit trail for role status change: {str(e)}")

    return BaseResponse(data=result)
