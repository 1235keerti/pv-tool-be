"""Case management controller module."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, status

from apps.case.schemas.request import CaseCreate
from apps.case.schemas.response import CaseResponse
from apps.case.services.case_service import CaseService
from apps.users.utils import permission_required
from core.utils.schema import BaseResponse

router = APIRouter(prefix="/cases", tags=["Cases"])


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
