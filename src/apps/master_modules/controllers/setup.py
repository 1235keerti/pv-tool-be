from typing import Annotated, Optional

from fastapi import APIRouter, Body, Depends, File, Path, Query, UploadFile, status

from apps.case.schemas.request import CaseNumberConfigurationCreate
from apps.case.schemas.response import CaseNumberConfigurationResponse
from apps.case.services.case_service import CaseService
from apps.master_modules.schemas.request import (
    CodeListLookupValueCreateRequest,
    LookupValuesBySlugsRequest,
    NFListLookupValueCreateRequest,
    UpdateCodeListLookupValueRequest,
    UpdateNFListLookupValueRequest,
)
from apps.master_modules.schemas.response import (
    CodeListLookupValueResponse,
    LookupResponse,
    NFListLookupValueResponse,
)
from apps.master_modules.services.setup import SetupService
from apps.users.models.user import Users
from apps.users.utils import current_user, permission_required
from core.utils.pagination import PaginatedResponse, PaginationParams
from core.utils.schema import BaseResponse, SuccessResponse

router = APIRouter(prefix="/setup", tags=["Setup"])


@router.post(
    "/imports/excel",
    status_code=status.HTTP_200_OK,
    name="Upload Excel file for master setup data",
    description="Upload an Excel file containing master setup data. The file should have a sheet named 'Lookup' and 'Lookup Values' with required columns.",
    operation_id="upload-excel-file",
)
async def upload_excel_file(
    file: Annotated[UploadFile, File(...)], service: Annotated[SetupService, Depends()]
) -> BaseResponse[SuccessResponse]:
    """
    Upload an Excel file containing master setup data.
    The file should have a sheet named 'Lookup' and 'Lookup Values' with required columns.
    """
    return BaseResponse(data=await service.process_excel_file(file=file))


@router.get(
    "/lookups/codelists",
    status_code=status.HTTP_200_OK,
    name="Get lookup list for code-list",
    description="Get list of all active lookup entries with their id, name, slug and type.",
    operation_id="get-codelist-lookup-list",
    dependencies=[Depends(permission_required(["setup"], ["code-list"]))],
)
async def get_codelist_lookup_list(
    service: Annotated[SetupService, Depends()],
    is_active: (
        Annotated[
            bool,
            Query(
                default=None,
                description="Filter by active status (true/false). Omit for all",
            ),
        ]
        | None
    ) = None,
    page: Annotated[int, Query(1, ge=1, description="Page number")] | None = 1,
    size: (
        Annotated[int, Query(10, ge=1, le=100, description="Items per page")] | None
    ) = 10,
    search: (
        Annotated[
            str | None,
            Query(
                None, description="Search by lookup name (contains, case-insensitive)"
            ),
        ]
        | None
    ) = None,
) -> BaseResponse[PaginatedResponse[LookupResponse]]:
    """
    Get list of all active lookup entries.
    Returns a list of lookup entries with their id, name, slug and type.
    """
    pagination_params = PaginationParams(page=page, size=size, search=search)
    return BaseResponse(
        data=await service.get_codelist_lookup_list(
            is_active=is_active, params=pagination_params
        )
    )


@router.get(
    "/lookups/nf-lists",
    status_code=status.HTTP_200_OK,
    name="Get lookup list for nf-list",
    description="Get list of all active lookup entries with their id, name, slug and type.",
    operation_id="get-nflist-lookup-list",
    dependencies=[Depends(permission_required(["setup"], ["null-flavour-list"]))],
)
async def get_nflist_lookup_list(
    service: Annotated[SetupService, Depends()],
    is_active: (
        Annotated[
            bool,
            Query(
                default=None,
                description="Filter by active status (true/false). Omit for all",
            ),
        ]
        | None
    ) = None,
    page: Annotated[int, Query(1, ge=1, description="Page number")] | None = 1,
    size: (
        Annotated[int, Query(10, ge=1, le=100, description="Items per page")] | None
    ) = 10,
    search: (
        Annotated[
            str | None,
            Query(
                None, description="Search by lookup name (contains, case-insensitive)"
            ),
        ]
        | None
    ) = None,
) -> BaseResponse[PaginatedResponse[LookupResponse]]:
    """
    Get list of all active lookup entries.
    Returns a list of lookup entries with their id, name, slug and type.
    """
    pagination_params = PaginationParams(page=page, size=size, search=search)
    return BaseResponse(
        data=await service.get_nflist_lookup_list(
            is_active=is_active, params=pagination_params
        )
    )


@router.get(
    "/lookups/codelists/{lookup_id}/values",
    status_code=status.HTTP_200_OK,
    name="Get codelist lookup values by lookup id",
    description="Get paginated list of lookup values for a given codelist lookup id.",
    operation_id="get-codelist-lookup-values",
    dependencies=[Depends(permission_required(["setup"], ["code-list"]))],
)
async def get_codelist_lookup_values(
    lookup_id: Annotated[str, Path(..., description="Lookup id")],
    service: Annotated[SetupService, Depends()],
    is_active: (
        Annotated[
            bool,
            Query(
                default=None,
                description="Filter by active status (true/false). Omit for all",
            ),
        ]
        | None
    ) = None,
    page: Annotated[int, Query(1, ge=1, description="Page number")] | None = 1,
    size: (
        Annotated[int, Query(10, ge=1, le=100, description="Items per page")] | None
    ) = 10,
    search: (
        Annotated[
            str | None,
            Query(
                None, description="Search by value name (contains, case-insensitive)"
            ),
        ]
        | None
    ) = None,
) -> BaseResponse[PaginatedResponse[CodeListLookupValueResponse]]:
    """
    Return lookup values for a specific codelist lookup. Only returns values for codelist type lookups.
    """
    pagination_params = PaginationParams(page=page, size=size, search=search)
    return BaseResponse(
        data=await service.get_codelist_lookup_values(
            lookup_id=lookup_id, is_active=is_active, params=pagination_params
        )
    )


@router.get(
    "/lookups/nf-lists/{lookup_id}/values",
    status_code=status.HTTP_200_OK,
    name="Get nflist lookup values by lookup id",
    description="Get paginated list of lookup values for a given nflist lookup id.",
    operation_id="get-nflist-lookup-values",
    dependencies=[Depends(permission_required(["setup"], ["null-flavour-list"]))],
)
async def get_nflist_lookup_values(
    lookup_id: Annotated[str, Path(..., description="Lookup id")],
    service: Annotated[SetupService, Depends()],
    is_active: (
        Annotated[
            bool,
            Query(
                default=None,
                description="Filter by active status (true/false). Omit for all",
            ),
        ]
        | None
    ) = None,
    page: Annotated[int, Query(1, ge=1, description="Page number")] | None = 1,
    size: (
        Annotated[int, Query(10, ge=1, le=100, description="Items per page")] | None
    ) = 10,
    search: (
        Annotated[
            str | None,
            Query(
                None, description="Search by value name (contains, case-insensitive)"
            ),
        ]
        | None
    ) = None,
) -> BaseResponse[PaginatedResponse[NFListLookupValueResponse]]:
    """
    Return lookup values for a specific nflist lookup. Only returns values for nflist type lookups.
    """
    pagination_params = PaginationParams(page=page, size=size, search=search)
    return BaseResponse(
        data=await service.get_nflist_lookup_values(
            lookup_id=lookup_id, is_active=is_active, params=pagination_params
        )
    )


@router.post(
    "/lookups/codelists/{lookup_id}/values",
    status_code=status.HTTP_201_CREATED,
    name="Create code-list lookup value",
    description="Create a lookup value for a given lookup id (code-list).",
    operation_id="create-lookup-value",
    dependencies=[Depends(permission_required(["setup"], ["code-list"]))],
)
async def create_lookup_value(
    lookup_id: Annotated[str, Path(..., description="Lookup id")],
    body: Annotated[
        CodeListLookupValueCreateRequest, Body(..., description="Request body")
    ],
    service: Annotated[SetupService, Depends()],
) -> BaseResponse[SuccessResponse]:
    """Create lookup value with name, r2, r3; is_active=True by default."""
    return BaseResponse(
        data=await service.create_codelist_lookup_value(
            lookup_id=lookup_id, **body.model_dump()
        )
    )


@router.post(
    "/lookups/nf-lists/{lookup_id}/values",
    status_code=status.HTTP_201_CREATED,
    name="Create nf-list lookup value",
    description="Create an nf-list lookup value for a given lookup id.",
    operation_id="create-nf-lookup-value",
    dependencies=[Depends(permission_required(["setup"], ["null-flavour-list"]))],
)
async def create_nf_lookup_value(
    lookup_id: Annotated[str, Path(..., description="Lookup id")],
    body: Annotated[
        NFListLookupValueCreateRequest, Body(..., description="Request body")
    ],
    service: Annotated[SetupService, Depends()],
) -> BaseResponse[SuccessResponse]:
    """Create nf-list lookup value with name; is_active=True by default."""
    return BaseResponse(
        data=await service.create_nflist_lookup_value(
            lookup_id=lookup_id, **body.model_dump()
        )
    )


@router.patch(
    "/lookups/codelists/values/{value_id}",
    status_code=status.HTTP_200_OK,
    name="Update codelist lookup value",
    description="Update a codelist lookup value. Allows updating name, e2b codes, and active status.",
    operation_id="update-codelist-lookup-value",
    dependencies=[Depends(permission_required(["setup"], ["code-list"]))],
)
async def update_codelist_lookup_value(
    value_id: Annotated[str, Path(..., description="Lookup value id")],
    body: Annotated[
        UpdateCodeListLookupValueRequest, Body(..., description="Request body")
    ],
    service: Annotated[SetupService, Depends()],
) -> BaseResponse[SuccessResponse]:
    """Update a codelist lookup value. Allows updating name, e2b codes, and active status."""
    return BaseResponse(
        data=await service.update_codelist_lookup_value(
            lookup_value_id=value_id, **body.model_dump()
        )
    )


@router.patch(
    "/lookups/nf-lists/values/{value_id}",
    status_code=status.HTTP_200_OK,
    name="Update nflist lookup value",
    description="Update an nflist lookup value. Only name and active status can be updated.",
    operation_id="update-nflist-lookup-value",
    dependencies=[Depends(permission_required(["setup"], ["null-flavour-list"]))],
)
async def update_nflist_lookup_value(
    value_id: Annotated[str, Path(..., description="Lookup value id")],
    body: Annotated[
        UpdateNFListLookupValueRequest, Body(..., description="Request body")
    ],
    service: Annotated[SetupService, Depends()],
) -> BaseResponse[SuccessResponse]:
    """Update an nflist lookup value. Only name and active status can be updated."""
    return BaseResponse(
        data=await service.update_nflist_lookup_value(
            lookup_value_id=value_id, **body.model_dump()
        )
    )


@router.post(
    "/lookups/values/search-by-slugs",
    status_code=status.HTTP_200_OK,
    name="Get lookup values by slugs",
    description=(
        "Accepts a list of slugs and returns a mapping from slug to its list of lookup values. "
        "If a slug is not found, an empty list is returned for that slug."
    ),
    operation_id="get-lookup-values-by-slugs",
)
async def get_lookup_values_by_slugs(
    body: Annotated[LookupValuesBySlugsRequest, Body(..., description="Request body")],
    service: Annotated[SetupService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
) -> BaseResponse[dict[str, list[dict]]]:
    """Get lookup values by slugs."""
    return BaseResponse(
        data=await service.get_lookup_values_by_slugs(**body.model_dump())
    )


@router.post(
    "/clients/{client_id}/case-number-configurations",
    status_code=status.HTTP_201_CREATED,
    response_model=BaseResponse[CaseNumberConfigurationResponse],
    name="Create Case Number Configuration",
    description="Create a new case number configuration",
    operation_id="create-case-configuration",
    dependencies=[Depends(permission_required(["setup"], ["aer-numbering"]))],
)
async def create_configuration(
    client_id: Annotated[str, Path(..., description="Client ID")],
    config: Annotated[CaseNumberConfigurationCreate, Body()],
    service: Annotated[CaseService, Depends()],
) -> BaseResponse[CaseNumberConfigurationResponse]:
    """Create a new case number configuration.

    Args:
        config: Configuration to create
        service: Case service instance

    Returns:
        Created configuration

    Raises:
        HTTPException: If validation fails
    """
    return BaseResponse(data=await service.create_configuration(client_id, config))


@router.get(
    "/clients/{client_id}/case-number-configurations",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[list[CaseNumberConfigurationResponse]],
    name="List Case Number Configurations",
    description="List all case number configurations with optional active status filter",
    operation_id="list-case-configurations",
    dependencies=[Depends(permission_required(["setup"], ["aer-numbering"]))],
)
async def list_configurations(
    client_id: Annotated[str, Path(..., description="Client ID")],
    service: Annotated[CaseService, Depends()],
    is_active: Annotated[
        Optional[bool], Query(description="Filter by active status (true/false)")
    ] = None,
) -> BaseResponse[list[CaseNumberConfigurationResponse]]:
    """List all case number configurations.

    Args:
        service: Case service instance
        is_active: Optional filter for active status (true/false)

    Returns:
        List of configurations matching the filter
    """
    return BaseResponse(
        data=await service.list_configurations(client_id=client_id, is_active=is_active)
    )


@router.put(
    "/clients/{client_id}/case-number-configurations/{config_id}/activation",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[CaseNumberConfigurationResponse],
    name="Set Active Configuration",
    description="Set a configuration as active",
    operation_id="set_active_configuration",
    dependencies=[Depends(permission_required(["setup"], ["aer-numbering"]))],
)
async def set_configuration_active(
    client_id: Annotated[str, Path(..., description="Client ID")],
    config_id: Annotated[str, Path(..., description="Configuration ID")],
    service: Annotated[CaseService, Depends()],
) -> BaseResponse[CaseNumberConfigurationResponse]:
    """Set a configuration as active.

    Args:
        config_id: ID of the configuration to activate
        service: Case service instance

    Returns:
        BaseResponse containing the activated configuration
    """
    return BaseResponse(
        data=await service.set_configuration_active(client_id, config_id)
    )


@router.patch(
    "/clients/{client_id}/case-number-configurations/{config_id}",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[CaseNumberConfigurationResponse],
    name="Update Case Number Configuration",
    description="Update an existing case number configuration",
    operation_id="update_case_configuration",
)
async def update_configuration(
    client_id: Annotated[str, Path(..., description="Client ID")],
    config_id: Annotated[str, Path(..., description="Configuration ID")],
    config: Annotated[CaseNumberConfigurationCreate, Body()],
    service: Annotated[CaseService, Depends()],
) -> BaseResponse[CaseNumberConfigurationResponse]:
    """Update a case number configuration.

    Args:
        config_id: Configuration ID to update
        config: Updated configuration data
        service: Case service instance

    Returns:
        Updated configuration

    Raises:
        HTTPException: If validation fails or configuration not found
    """

    return BaseResponse(
        data=await service.update_configuration(client_id, config_id, config)
    )
