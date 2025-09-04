"""Controller for Company Product."""

import logging
from typing import Annotated, Optional

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Path,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi_pagination import Page, Params
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from apps.company_product.constants import CompanyProductMessage, CompanyProductSortBy
from apps.company_product.models.company_product import (
    CompanyProductActiveSubstanceLink,
)
from apps.company_product.schemas.request import (
    CreateCompanyProductRequest,
    UpdateCompanyProductRequest,
)
from apps.company_product.schemas.response import (
    CompanyProductBaseResponse,
    CompanyProductStatusResponse,
)
from apps.company_product.services.company_product import CompanyProductService
from apps.system_audit_trial.constants import AuditLogModule
from apps.system_audit_trial.services import SystemAuditTrialService
from apps.users.utils import current_user, permission_required
from constants.messages import STATUS_CHANGED_REASON
from core.utils.schema import BaseResponse

router = APIRouter(prefix="/company-products", tags=["Company Products"])

logger = logging.getLogger(__name__)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=BaseResponse,
    name="Create Company Product",
    description="Create a new company product with associated active substances",
    operation_id="create-company-product",
    dependencies=[Depends(permission_required(["settings"], ["company-product"]))],
)
async def create_company_product(
    request: Request,
    body: Annotated[CreateCompanyProductRequest, Body()],
    service: Annotated[CompanyProductService, Depends()],
    user: Annotated[tuple[dict, str], Depends(current_user)],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse:
    """
    Create a new company product with associated active substances.

    Args:
        type_of_product (str): The company product's type of product
        product_description (str): The company product's product description
        authorisation_no (str): The company product's authorisation number
        country_of_authorisation_id (str): The company product's country of authorisation ID
        name_of_holder (str): The company product's name of holder
        form_of_admin_id (str): The company product's form of admin ID
        approval_start_date (str): The company product's approval start date (YYYY-MM-DD)
        route_of_administration_id (str): The company product's route of administration ID
        product_authorisation (bool): The company product's product authorisation status
        marketing_status (bool): The company product's marketing status
        approval_type_id (str): The company product's approval type ID
        active_substance_ids (list[str]): List of active substance IDs to associate

    Returns:
        BaseResponse: Success message

    Raises:
        Various validation errors if validation fails
    """
    result = await service.create_company_product(
        type_of_product=body.type_of_product,
        product_description=body.product_description,
        authorisation_no=body.authorisation_no,
        country_of_authorisation_id=body.country_of_authorisation_id,
        name_of_holder=body.name_of_holder,
        form_of_admin_id=body.form_of_admin_id,
        approval_start_date=body.approval_start_date,
        route_of_administration_id=body.route_of_administration_id,
        product_authorisation=body.product_authorisation,
        marketing_status=body.marketing_status,
        approval_type_id=body.approval_type_id,
        synonym=body.synonym,
        active_substance_ids=body.active_substance_ids,
        user_id=user.get("user").id,
        client_id=user.get("client_id"),
    )

    # Create audit trail
    active_substance_ids = await service.session.scalars(
        select(CompanyProductActiveSubstanceLink)
        .where(CompanyProductActiveSubstanceLink.company_product_id == result.id)
        .options(selectinload(CompanyProductActiveSubstanceLink.active_substance))
    )
    active_substance_ids = [
        substance.active_substance.slug for substance in active_substance_ids
    ]

    new_data = {
        "type_of_product": result.type_of_product_rel.name,
        "product_description": result.product_description,
        "authorisation_no": result.authorisation_no,
        "country_of_authorisation_id": result.country_of_authorisation.name,
        "name_of_holder": result.name_of_holder,
        "form_of_admin_id": result.form_of_admin.name,
        "approval_start_date": result.approval_start_date,
        "route_of_administration_id": result.route_of_administration.name,
        "product_authorisation": result.product_authorisation,
        "marketing_status": result.marketing_status,
        "approval_type_id": result.approval_type.name,
        "synonym": result.synonym,
        "active_substance_ids": active_substance_ids,
    }
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=result.id,
            session_record_name=result.slug,
            module_name=AuditLogModule.COMPANY_PRODUCT,
            old_data=None,
            new_data=new_data,
            reason="New company product created",
            record_name=result.slug,
        )
    except Exception as e:
        logger.error(
            f"Failed to create audit trail for company product creation: {str(e)}"
        )

    return BaseResponse(data={"message": CompanyProductMessage.COMPANY_PRODUCT_CREATED})


@router.post(
    "/imports/excel",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse,
    name="Import Company Products and Active Substances from Excel",
    description="Import company products and active substances from an Excel file with two sheets",
    operation_id="import-company-products-excel",
    dependencies=[Depends(permission_required(["settings"], ["company-product"]))],
)
async def import_company_products_excel(
    request: Request,
    file: Annotated[
        UploadFile,
        File(description="Excel file with company products and active substances"),
    ],
    service: Annotated[CompanyProductService, Depends()],
    user: Annotated[tuple[dict, str], Depends(current_user)],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse:
    """
    Import company products and active substances from an Excel file.

    The Excel file should contain two sheets:
    1. "Company Products" - with company product data
    2. "Active Substances" - with active substance data and mapping

    Args:
        file: Excel file containing the data
        service: CompanyProductService instance
        user: Current user
        audit_service: SystemAuditTrialService instance

    Returns:
        Success message with import summary

    Raises:
        Various validation errors if import fails
    """
    result = await service.import_from_excel(
        file=file, user_id=user.get("user").id, client_id=user.get("client_id")
    )

    # Create audit trail for bulk import
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=None,
            session_record_name="Company Product Excel Import",
            module_name=AuditLogModule.COMPANY_PRODUCT,
            old_data=None,
            new_data={"import_summary": result},
            reason="Bulk import from Excel file",
            record_name="Company Product Excel Import",
        )
    except Exception as e:
        logger.error(f"Failed to create audit trail for Excel import: {str(e)}")

    return BaseResponse(
        data={"message": "Excel import completed successfully", "summary": result}
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[Page[CompanyProductBaseResponse]],
    name="Get Company Products",
    description="Get paginated list of company products with optional filters",
    operation_id="get-company-products",
    dependencies=[Depends(permission_required(["settings"], ["company-product"]))],
)
async def get_company_products(
    params: Annotated[Params, Depends()],
    user: Annotated[tuple[dict, str], Depends(current_user)],
    is_active: Annotated[
        Optional[bool], Query(description="Filter by active status")
    ] = None,
    type_of_products: Annotated[
        Optional[list[str]], Query(description="Filter by product type")
    ] = None,
    product_description: Annotated[
        Optional[str], Query(description="Filter by product description")
    ] = None,
    authorisation_no: Annotated[
        Optional[str], Query(description="Filter by authorisation number")
    ] = None,
    country_of_authorisation_ids: Annotated[
        Optional[list[str]], Query(description="Filter by country of authorisation")
    ] = None,
    form_of_admin_ids: Annotated[
        Optional[list[str]], Query(description="Filter by form of admin")
    ] = None,
    active_substance_ids: Annotated[
        Optional[list[str]], Query(description="Filter by active substance")
    ] = None,
    order_by: Annotated[
        Optional[CompanyProductSortBy], Query(description="Order by field")
    ] = None,
    service: Annotated[CompanyProductService, Depends()] = None,
) -> BaseResponse[Page[CompanyProductBaseResponse]]:
    """
    Get paginated list of company products with optional filters.

    Args:
        params: Pagination parameters
        is_active: Filter by active status
        type_of_products: Filter by product type
        product_description: Filter by product description
        authorisation_no: Filter by authorisation number
        country_of_authorisation_ids: Filter by country of authorisation
        form_of_admin_ids: Filter by form of admin
        active_substance_ids: Filter by active substance
        order_by: Order by field
        service: CompanyProductService instance

    Returns:
        Paginated list of company products
    """
    result = await service.get_company_products(
        params=params,
        is_active=is_active,
        type_of_products=type_of_products,
        product_description=product_description,
        authorisation_no=authorisation_no,
        country_of_authorisation_ids=country_of_authorisation_ids,
        form_of_admin_ids=form_of_admin_ids,
        active_substance_ids=active_substance_ids,
        order_by=order_by,
        client_id=user.get("client_id"),
    )

    return BaseResponse(data=result)


@router.get(
    "/{company_product_id}",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[CompanyProductBaseResponse],
    name="Get Company Product by ID",
    description="Get a company product by its ID with associated active substances",
    operation_id="get-company-product-by-id",
    dependencies=[Depends(permission_required(["settings"], ["company-product"]))],
)
async def get_company_product_by_id(
    company_product_id: Annotated[str, Path(description="The company product's ID")],
    user: Annotated[tuple[dict, str], Depends(current_user)],
    service: Annotated[CompanyProductService, Depends()] = None,
) -> BaseResponse[CompanyProductBaseResponse]:
    """
    Get a company product by ID with associated active substances.

    Args:
        company_product_id: The company product's ID
        service: CompanyProductService instance

    Returns:
        The company product details with active substances

    Raises:
        CompanyProductNotFoundError: If the company product is not found
    """
    result = await service.get_company_product_by_id(
        company_product_id, client_id=user.get("client_id")
    )

    return BaseResponse(data=result)


@router.put(
    "/{company_product_id}",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse,
    name="Update Company Product",
    description="Update an existing company product and its active substance associations",
    operation_id="update-company-product",
    dependencies=[Depends(permission_required(["settings"], ["company-product"]))],
)
async def update_company_product(
    request: Request,
    company_product_id: Annotated[str, Path(description="The company product's ID")],
    body: Annotated[UpdateCompanyProductRequest, Body()],
    service: Annotated[CompanyProductService, Depends()] = None,
    user: Annotated[tuple[dict, str], Depends(current_user)] = None,
    audit_service: Annotated[SystemAuditTrialService, Depends()] = None,
) -> BaseResponse:
    """
    Update an existing company product and its active substance associations.

    Args:
        company_product_id: The company product's ID
        body: Update data
        service: CompanyProductService instance
        user: Current user
        audit_service: SystemAuditTrialService instance

    Returns:
        Success message

    Raises:
        CompanyProductNotFoundError: If the company product is not found
        Various validation errors if validation fails
    """
    # Get old data for audit trail
    old_data = None
    try:
        old_product = await service.get_company_product_by_id(
            company_product_id, client_id=user.get("client_id")
        )
        old_data = {
            "type_of_product": old_product.type_of_product.name,
            "product_description": old_product.product_description,
            "authorisation_no": old_product.authorisation_no,
            "country_of_authorisation_id": old_product.country_of_authorisation.name,
            "name_of_holder": old_product.name_of_holder,
            "form_of_admin_id": old_product.form_of_admin.name,
            "approval_start_date": old_product.approval_start_date.strftime("%Y-%m-%d"),
            "route_of_administration_id": old_product.route_of_administration.name,
            "product_authorisation": old_product.product_authorisation,
            "marketing_status": old_product.marketing_status,
            "approval_type_id": old_product.approval_type.name,
            "synonym": old_product.synonym,
            "active_substance_ids": [
                substance.slug for substance in old_product.active_substances
            ],
        }
    except Exception as e:
        logger.warning(f"Could not get old data for audit trail: {str(e)}")

    # Update the company product
    result = await service.update_company_product(
        company_product_id=company_product_id,
        type_of_product=body.type_of_product,
        product_description=body.product_description,
        authorisation_no=body.authorisation_no,
        country_of_authorisation_id=body.country_of_authorisation_id,
        name_of_holder=body.name_of_holder,
        form_of_admin_id=body.form_of_admin_id,
        approval_start_date=body.approval_start_date,
        route_of_administration_id=body.route_of_administration_id,
        product_authorisation=body.product_authorisation,
        marketing_status=body.marketing_status,
        approval_type_id=body.approval_type_id,
        synonym=body.synonym,
        active_substance_ids=body.active_substance_ids,
        user_id=user.get("user").id,
        client_id=user.get("client_id"),
    )

    # Create audit trail
    new_data = {
        "type_of_product": result.type_of_product_rel.name,
        "product_description": result.product_description,
        "authorisation_no": result.authorisation_no,
        "country_of_authorisation_id": result.country_of_authorisation.name,
        "name_of_holder": result.name_of_holder,
        "form_of_admin_id": result.form_of_admin.name,
        "approval_start_date": result.approval_start_date,
        "route_of_administration_id": result.route_of_administration.name,
        "product_authorisation": result.product_authorisation,
        "marketing_status": result.marketing_status,
        "approval_type_id": result.approval_type.name,
        "synonym": result.synonym,
        "active_substance_ids": [
            substance.slug for substance in result.active_substances
        ],
    }
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=result.id,
            session_record_name=result.slug,
            module_name=AuditLogModule.COMPANY_PRODUCT,
            old_data=old_data,
            new_data=new_data,
            reason=body.reason,
            record_name=result.slug,
        )
    except Exception as e:
        logger.error(
            f"Failed to create audit trail for company product update: {str(e)}"
        )

    return BaseResponse(data={"message": CompanyProductMessage.COMPANY_PRODUCT_UPDATED})


@router.patch(
    "/{company_product_id}/status",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[CompanyProductStatusResponse],
    name="Update Company Product Status",
    description="Update the active status of a company product",
    operation_id="update-company-product-status",
    dependencies=[Depends(permission_required(["settings"], ["company-product"]))],
)
async def update_company_product_status(
    request: Request,
    company_product_id: Annotated[str, Path(description="The company product's ID")],
    service: Annotated[CompanyProductService, Depends()] = None,
    user: Annotated[tuple[dict, str], Depends(current_user)] = None,
    audit_service: Annotated[SystemAuditTrialService, Depends()] = None,
) -> BaseResponse[CompanyProductStatusResponse]:
    """
    Update the active status of a company product.

    Args:
        company_product_id: The company product's ID
        service: CompanyProductService instance
        user: Current user
        audit_service: SystemAuditTrialService instance

    Returns:
        The updated company product status

    Raises:
        CompanyProductNotFoundError: If the company product is not found
    """
    # Get existing company product data for audit comparison
    existing_company_product = await service.get_company_product_by_id(
        company_product_id, client_id=user.get("client_id")
    )
    old_data = {
        "is_active": "Active" if existing_company_product.is_active else "Inactive"
    }

    result = await service.update_company_product_status(
        company_product_id=company_product_id,
        user_id=user.get("user").id,
        client_id=user.get("client_id"),
    )

    # Create audit trail for status change (with error handling)
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            record_id=company_product_id,
            session_record_name=existing_company_product.slug,
            module_name=AuditLogModule.COMPANY_PRODUCT,
            old_data=old_data,
            new_data={"is_active": "Active" if result.is_active else "Inactive"},
            reason=STATUS_CHANGED_REASON,
            record_name=existing_company_product.slug,
        )
    except Exception as e:
        # Log the audit trail error but don't fail the main operation
        logger.error(
            f"Failed to create audit trail for company product status change: {str(e)}"
        )

    return BaseResponse(data=result)
