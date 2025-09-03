"""Case management controller module."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Body, Depends, File, Path, Query, UploadFile, status

from apps.case.schemas.request import CaseCreate, CaseIntakeHistoryFilter
from apps.case.schemas.response import CaseIntakeHistoryItem, CaseResponse
from apps.case.services.case_service import CaseService
from apps.document_intake.models.document_intake import (
    DocumentIntakeSource,
    DocumentIntakeStatus,
)
from apps.users.utils import current_user, permission_required
from core.types import DocumentType
from core.utils.pagination import PaginatedResponse
from core.utils.schema import BaseResponse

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
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 10,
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
        page: Page number
        page_size: Items per page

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
        page=page,
        page_size=page_size,
    )
    return BaseResponse(data=await service.list_case_intake_history(filters))


# These is just for testing purpose i will remove it.
@router.post(
    "/upload",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[CaseResponse],
    name="Upload File",
    description="Upload a file",
    operation_id="upload-file",
    dependencies=[Depends(current_user)],
)
async def upload_file(
    file: Annotated[UploadFile, File(...)], service: Annotated[CaseService, Depends()]
) -> BaseResponse[dict]:
    """
    Accepts a multipart file and delegates upload to the S3 service.
    Returns a success message and the uploaded object key (or URL).
    """

    # Run the (sync) boto3 upload in a thread so it won't block the event loop
    s3_key = await service.upload_file_to_s3(file)

    return BaseResponse(
        {
            "message": "File uploaded successfully.",
            "key": s3_key,  # or "url": s3_url if your service returns a URL
            "filename": file.filename,
        }
    )


@router.get(
    "/{case_number}",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[CaseResponse],
    name="Get Case",
    description="Get a case by ID",
    operation_id="get-case-by-number",
)
async def get_case(
    case_number: Annotated[str, Path(..., description="Case number")],
    service: Annotated[CaseService, Depends()],
) -> BaseResponse[CaseResponse]:
    """Get a case by ID.

    Args:
        case_number: ID of the case to retrieve
        service: Case service instance

    Returns:
        BaseResponse containing the case details
    """
    return BaseResponse(data=await service.get_case(case_number))
