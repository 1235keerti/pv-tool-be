"""Case management controller module."""

from datetime import datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Path,
    Query,
    UploadFile,
    status,
)
from fastapi_pagination import Page, Params

from apps.case.schemas.request import (
    CaseCreate,
    CaseDetailsUpdate,
    CaseIntakeHistoryFilter,
    CaseListFilter,
)
from apps.case.schemas.response import (
    CaseDetailsResponse,
    CaseIntakeHistoryItem,
    CaseListItem,
    CaseResponse,
)
from apps.case.services.case_intake import CaseIntakeService
from apps.case.services.case_service import CaseService
from apps.case.types.common_types import CaseProcessingMethod, CaseStatus
from apps.document_intake.models.document_intake import (
    DocumentIntakeSource,
    DocumentIntakeStatus,
)
from apps.users.models.user import Users
from apps.users.utils import current_user, permission_required
from core.types import DocumentType
from core.utils.pagination import PaginatedResponse
from core.utils.schema import BaseResponse, SuccessResponse

router = APIRouter(prefix="/cases", tags=["Case Management"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=BaseResponse[CaseResponse],
    name="Create Case",
    description="Create a new case",
    operation_id="create-case",
    dependencies=[Depends(permission_required(["setup"], ["aer-numbering"]))],
)
async def create_case(
    case: Annotated[CaseCreate, Body()], service: Annotated[CaseService, Depends()]
) -> BaseResponse[CaseResponse]:
    """Create a new case.

    Args:
        case: Case to create
        service: Case service instance

    Returns:
        BaseResponse containing the created case
    """
    return BaseResponse(data=await service.create_case(case))


@router.post(
    "/intake",
    status_code=status.HTTP_202_ACCEPTED,
    name="Case Intake",
    description="Upload Excel files for case intake processing",
    operation_id="case-intake",
)
async def case_intake(
    processing_method: Annotated[
        CaseProcessingMethod, Form(..., description="Case processing method")
    ],
    files: Annotated[
        list[UploadFile], File(..., description="PDF files to process (max 10 files)")
    ],
    service: Annotated[CaseIntakeService, Depends()],
    user: Annotated[Users, Depends(current_user)],
) -> BaseResponse[SuccessResponse]:
    """Handle case intake from PDF files.

    Args:
        processing_method: Method to process the cases (automatic/manual)
        files: List of PDF files to process
        service: Case service instance

    Returns:
        BaseResponse containing the intake processing details
    """

    return BaseResponse(
        data=await service.process_case_intake(
            processing_method=processing_method,
            files=files,
            user_email=user.get("user").email,
            client_id=user.get("client_id"),
        )
    )


@router.get(
    "/case-processing-list",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[PaginatedResponse[CaseIntakeHistoryItem]],
    name="List Case Processing History",
    description="Get paginated list of case processing history with filters",
    operation_id="list-case-processing-history",
    dependencies=[Depends(current_user)],
)
async def list_case_processing_history(
    service: Annotated[CaseService, Depends()],
    params: Annotated[Params, Depends(Params)],
    processing_id: Annotated[
        str | None, Query(description="Filter by processing ID")
    ] = None,
    source: Annotated[
        DocumentIntakeSource | None, Query(description="Filter by source")
    ] = None,
    intake_by: Annotated[str | None, Query(description="Filter by intake by")] = None,
    date_of_intake_from: Annotated[
        datetime | None, Query(description="Filter by date of intake from")
    ] = None,
    code: Annotated[
        DocumentType | None, Query(description="Filter by document type")
    ] = None,
    status: Annotated[
        DocumentIntakeStatus | None, Query(description="Filter by status")
    ] = None,
) -> BaseResponse[PaginatedResponse[CaseIntakeHistoryItem]]:
    """Get paginated list of case processing history with filters.

    Args:
        service: Case service instance
        processing_id: Filter by processing ID
        source: Filter by source
        intake_by: Filter by intake by
        date_of_intake_from: Filter by date of intake from
        document_type: Filter by document type
        status: Filter by status
        params: Pagination parameters

    Returns:
        BaseResponse containing paginated list of case processing history items
    """
    filters = CaseIntakeHistoryFilter(
        processing_id=processing_id,
        source=source,
        intake_by=intake_by,
        date_of_intake_from=date_of_intake_from,
        code=code,
        status=status,
    )
    return BaseResponse(data=await service.list_case_intake_history(filters, params))


# @router.get(
#     "/{case_number}",
#     status_code=status.HTTP_200_OK,
#     response_model=BaseResponse[CaseResponse],
#     name="Get Case",
#     description="Get a case by ID",
#     operation_id="get-case-by-number",
# )
# async def get_case(
#     case_number: Annotated[str, Path(..., description="Case number")],
#     service: Annotated[CaseService, Depends()],
# ) -> BaseResponse[CaseResponse]:
#     """Get a case by ID.

#     Args:
#         case_number: ID of the case to retrieve
#         service: Case service instance

#     Returns:
#         BaseResponse containing the case details
#     """
#     return BaseResponse(data=await service.get_case(case_number))


@router.get(
    "/get-case-details/{case_id}",
    status_code=status.HTTP_200_OK,
    name="Get case details",
    description="Get detailed information about a specific case including client and lookup values",
    operation_id="get-case-details",
    dependencies=[Depends(current_user)],
)
async def get_case_details(
    case_id: Annotated[str, Path(..., description="Case ID")],
    service: Annotated[CaseService, Depends()],
) -> BaseResponse[CaseDetailsResponse]:
    """Get case details endpoint.

    Args:
        case_id: The ID of the case to fetch
        service: Case service instance

    Returns:
        CaseDetailsResponse: The case details with all relationships

    Raises:
        HTTPException: If case is not found
    """

    return BaseResponse(data=await service.get_case_details(case_id=case_id))


@router.patch(
    "/update-case-details/{case_id}",
    status_code=status.HTTP_200_OK,
    name="Update case details",
    description="Update case details for any section",
    operation_id="update-case-details",
    dependencies=[Depends(current_user)],
)
async def update_case_details(
    case_id: Annotated[str, Path(..., description="Case ID")],
    update_data: Annotated[
        CaseDetailsUpdate, Body(..., description="Case details to update")
    ],
    service: Annotated[CaseService, Depends()],
) -> BaseResponse[SuccessResponse]:
    """Update case details endpoint.

    Args:
        case_id: The ID of the case to update
        update_data: The case details to update
        service: Case service instance

    Returns:
        BaseResponse[SuccessResponse]: Success response after update
    """
    return BaseResponse(
        data=await service.update_case_details(case_id=case_id, update_data=update_data)
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[Page[CaseListItem]],
    name="List Cases",
    description="Get paginated list of cases with filters",
    operation_id="list-cases",
    dependencies=[Depends(current_user)],
)
async def list_cases(
    service: Annotated[CaseService, Depends()],
    params: Annotated[Params, Depends(Params)],
    case_number: Annotated[
        str | None, Query(description="Filter by case number")
    ] = None,
    status: Annotated[
        CaseStatus | None, Query(description="Filter by case status")
    ] = None,
    ird_from: Annotated[
        datetime | None, Query(description="Filter by IRD from date")
    ] = None,
    ird_to: Annotated[
        datetime | None, Query(description="Filter by IRD to date")
    ] = None,
    lrd_from: Annotated[
        datetime | None, Query(description="Filter by LRD from date")
    ] = None,
    lrd_to: Annotated[
        datetime | None, Query(description="Filter by LRD to date")
    ] = None,
) -> BaseResponse[Page[CaseListItem]]:
    """Get paginated list of cases with filters.

    Args:
        service: Case service instance
        params: Pagination parameters
        case_number: Filter by case number
        status: Filter by case status
        ird_from: Filter by IRD from date
        ird_to: Filter by IRD to date
        lrd_from: Filter by LRD from date
        lrd_to: Filter by LRD to date

    Returns:
        BaseResponse containing paginated list of cases
    """
    filters = CaseListFilter(
        case_number=case_number,
        status=status,
        ird_from=ird_from,
        ird_to=ird_to,
        lrd_from=lrd_from,
        lrd_to=lrd_to,
    )
    return BaseResponse(data=await service.list_cases(filters, params))
