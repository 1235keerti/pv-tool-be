"""Services for Company Product."""

import re
from datetime import datetime
from typing import Annotated, Optional
import pandas as pd
import logging

from fastapi import Depends, UploadFile
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from sqlalchemy import and_, select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from apps.company_product.constants import CompanyProductMessage, CompanyProductSortBy, CompanyProductType
from apps.company_product.exceptions.company_product import (
    CompanyProductNotFoundError,
    InvalidCountryOfAuthorisationError,
    InvalidFormOfAdminError,
    InvalidRouteOfAdministrationError,
    InvalidApprovalTypeError,
    DuplicateAuthorisationNumberError,
    SlugAlreadyExistsError,
    ActiveSubstanceNotFoundError,
    ActiveSubstanceNotActiveError,
)
from apps.company_product.models.company_product import CompanyProduct, CompanyProductActiveSubstanceLink
from apps.company_product.models.active_substance import ActiveSubstance
from apps.company_product.schemas.response import (
    CompanyProductBaseResponse,
    CompanyProductStatusResponse,
    CompanyProductLookupResponse,
    CompanyProductActiveSubstanceResponse,
)
from apps.company_product.schemas.request import ExcelCompanyProductRow, ExcelActiveSubstanceRow
from apps.master_modules.models.setup import LookupValuesModel
from core.db import db_session
from core.utils.pagination import PaginationParams
from core.utils.slug_utils import generate_slug

logger = logging.getLogger(__name__)


class CompanyProductService:
    """Service for handling company product operations."""

    def __init__(self, session: Annotated[AsyncSession, Depends(db_session)]) -> None:
        """
        Initialize CompanyProductService with database session.

        Args:
            session: Database session for company product operations
        """
        self.session = session

    async def _validate_lookup_value(self, lookup_id: str, lookup_type: str) -> None:
        """
        Validate that the lookup value exists and is active.

        Args:
            lookup_id: The lookup value ID to validate
            lookup_type: The type of lookup value for error messages

        Raises:
            Various validation errors based on lookup type
        """
        lookup_value = await self.session.scalar(
            select(LookupValuesModel).where(
                and_(
                    LookupValuesModel.id == lookup_id,
                    LookupValuesModel.is_active == True
                )
            )
        )
        if not lookup_value:
            if lookup_type == "country_of_authorisation":
                raise InvalidCountryOfAuthorisationError()
            elif lookup_type == "form_of_admin":
                raise InvalidFormOfAdminError()
            elif lookup_type == "route_of_administration":
                raise InvalidRouteOfAdministrationError()
            elif lookup_type == "approval_type":
                raise InvalidApprovalTypeError()

    async def _validate_active_substances(self, active_substance_ids: list[str]) -> None:
        """
        Validate that all active substances exist and are active.

        Args:
            active_substance_ids: List of active substance IDs to validate

        Raises:
            ActiveSubstanceNotFoundError: If any active substance is not found
            ActiveSubstanceNotActiveError: If any active substance is not active
        """
        if not active_substance_ids:
            return

        # Check if all active substances exist and are active
        query = select(ActiveSubstance).where(
            and_(
                ActiveSubstance.id.in_(active_substance_ids),
                ActiveSubstance.is_active == True
            )
        )
        active_substances = await self.session.scalars(query)
        active_substance_list = active_substances.all()

        if len(active_substance_list) != len(active_substance_ids):
            raise ActiveSubstanceNotFoundError()

        for active_substance in active_substance_list:
            if not active_substance.is_active:
                raise ActiveSubstanceNotActiveError()

    async def _check_duplicate_authorisation_number(self, authorisation_no: str, company_product_id: str = None) -> None:
        """
        Check for duplicate authorisation number.

        Args:
            authorisation_no: The authorisation number to check
            company_product_id: The company product ID to exclude from duplicate check (for updates)

        Raises:
            DuplicateAuthorisationNumberError: If authorisation number already exists
        """
        query = select(CompanyProduct).where(CompanyProduct.authorisation_no == authorisation_no)
        if company_product_id:
            query = query.where(CompanyProduct.id != company_product_id)

        existing_product = await self.session.scalar(query)
        if existing_product:
            raise DuplicateAuthorisationNumberError()

    async def _check_duplicate_product_id(self, product_id: str, company_product_id: str = None) -> None:
        """
        Check for duplicate product ID.

        Args:
            product_id: The product ID to check
            company_product_id: The company product ID to exclude from duplicate check (for updates)

        Raises:
            ValueError: If product ID already exists
        """
        query = select(CompanyProduct).where(CompanyProduct.product_id == product_id)
        if company_product_id:
            query = query.where(CompanyProduct.id != company_product_id)

        existing_product = await self.session.scalar(query)
        if existing_product:
            raise ValueError(f"Product ID '{product_id}' already exists")

    async def _find_lookup_value_by_name(self, name: str, lookup_type: str) -> Optional[str]:
        """
        Find lookup value ID by name and type.

        Args:
            name: The name to search for
            lookup_type: The type of lookup value

        Returns:
            The lookup value ID if found, None otherwise
        """
        lookup_value = await self.session.scalar(
            select(LookupValuesModel).where(
                and_(
                    LookupValuesModel.name == name,
                    LookupValuesModel.lookup_type == lookup_type,
                    LookupValuesModel.is_active == True
                )
            )
        )
        return lookup_value.id if lookup_value else None

    async def _parse_approval_date(self, date_str: str) -> datetime:
        """
        Parse approval date from various formats.

        Args:
            date_str: Date string in various formats

        Returns:
            Parsed datetime object

        Raises:
            ValueError: If date cannot be parsed
        """
        date_formats = ["%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d-%m-%y"]
        
        for fmt in date_formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except ValueError:
                continue
        
        raise ValueError(f"Unable to parse date: {date_str}. Supported formats: DD/MM/YYYY, DD/MM/YY, YYYY-MM-DD")

    async def _parse_boolean_field(self, value: str) -> bool:
        """
        Parse boolean field from string.

        Args:
            value: String value to parse

        Returns:
            Boolean value
        """
        if isinstance(value, bool):
            return value
        
        if isinstance(value, str):
            value = value.strip().lower()
            return value in ['yes', 'true', '1', 'active']
        
        return False

    async def _generate_unique_slug(self, type_of_product: str, product_description: str, authorisation_no: str) -> str:
        """
        Generate a unique slug for the company product.

        Args:
            type_of_product: The type of product
            product_description: The product description
            authorisation_no: The authorisation number

        Returns:
            A unique slug for the company product
        """
        base_slug = generate_slug(f"{type_of_product}-{product_description}-{authorisation_no}")
        slug = base_slug
        counter = 1

        while True:
            existing_slug = await self.session.scalar(
                select(CompanyProduct).where(CompanyProduct.slug == slug)
            )
            if not existing_slug:
                break
            slug = f"{base_slug}-{counter}"
            counter += 1

        return slug

    async def _find_lookup_value_by_name(self, name: str, lookup_type: str) -> Optional[str]:
        """
        Find lookup value ID by name and type.

        Args:
            name: The name to search for
            lookup_type: The type of lookup value

        Returns:
            The lookup value ID if found, None otherwise
        """
        lookup_value = await self.session.scalar(
            select(LookupValuesModel).where(
                and_(
                    LookupValuesModel.name == name,
                    LookupValuesModel.lookup_type == lookup_type,
                    LookupValuesModel.is_active == True
                )
            )
        )
        return lookup_value.id if lookup_value else None

    async def _parse_approval_date(self, date_str: str) -> datetime:
        """
        Parse approval date from various formats.

        Args:
            date_str: Date string in various formats

        Returns:
            Parsed datetime object

        Raises:
            ValueError: If date cannot be parsed
        """
        date_formats = ["%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d-%m-%y"]
        
        for fmt in date_formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except ValueError:
                continue
        
        raise ValueError(f"Unable to parse date: {date_str}. Supported formats: DD/MM/YYYY, DD/MM/YY, YYYY-MM-DD")

    async def _parse_boolean_field(self, value: str) -> bool:
        """
        Parse boolean field from string.

        Args:
            value: String value to parse

        Returns:
            Boolean value
        """
        if isinstance(value, bool):
            return value
        
        if isinstance(value, str):
            value = value.strip().lower()
            return value in ['yes', 'true', '1', 'active']
        
        return False

    async def import_from_excel(self, file: UploadFile, user_id: str) -> dict:
        """
        Import company products and active substances from Excel file.

        Args:
            file: Excel file containing the data
            user_id: ID of the user performing the import

        Returns:
            Import summary with counts and any errors

        Raises:
            Various validation errors if import fails
        """
        try:
            # Read Excel file
            excel_file = pd.ExcelFile(file.file)
            required_sheets = ["Company Products", "Active Substances"]
            
            if not set(required_sheets).issubset(set(excel_file.sheet_names)):
                raise ValueError(f"Excel file must contain sheets: {', '.join(required_sheets)}")
            
            # Read company products sheet
            company_products_df = pd.read_excel(
                excel_file, 
                sheet_name="Company Products", 
                keep_default_na=False
            )
            
            if company_products_df.empty:
                raise ValueError("Company Products sheet is empty")
            
            # Read active substances sheet
            active_substances_df = pd.read_excel(
                excel_file, 
                sheet_name="Active Substances", 
                keep_default_na=False
            )
            
            if active_substances_df.empty:
                raise ValueError("Active Substances sheet is empty")
            
            # Validate required columns
            required_company_columns = [
                "Slug", "Product Id", "Type Of Product", "Product discription", 
                "Authorisation / Application Number", "Country of Authorisation / Application",
                "Name of Holder / Applicant", "Form of Admin", "Approval start date",
                "Route of Administration", "Product Authorization", "Marketing status",
                "Approval type", "Status"
            ]
            
            required_substance_columns = [
                "company_product_slug", "Active ingrediant", "TermID Version Date/Number",
                "TermID", "Strength (number)", "Strength (unit)"
            ]
            
            missing_company_cols = [col for col in required_company_columns if col not in company_products_df.columns]
            missing_substance_cols = [col for col in required_substance_columns if col not in active_substances_df.columns]
            
            if missing_company_cols:
                raise ValueError(f"Missing columns in Company Products sheet: {', '.join(missing_company_cols)}")
            
            if missing_substance_cols:
                raise ValueError(f"Missing columns in Active Substances sheet: {', '.join(missing_substance_cols)}")
            
            # Process company products
            company_products_created = 0
            company_products_updated = 0
            company_products_errors = []
            
            for index, row in company_products_df.iterrows():
                try:
                    # Check if product already exists by product_id
                    existing_product = await self.session.scalar(
                        select(CompanyProduct).where(CompanyProduct.product_id == row["Product Id"])
                    )
                    
                    # Find lookup values
                    country_id = await self._find_lookup_value_by_name(row["Country of Authorisation / Application"], "country")
                    form_admin_id = await self._find_lookup_value_by_name(row["Form of Admin"], "form_of_administration")
                    route_admin_id = await self._find_lookup_value_by_name(row["Route of Administration"], "route_of_administration")
                    approval_type_id = await self._find_lookup_value_by_name(row["Approval type"], "approval_type")
                    
                    if not all([country_id, form_admin_id, route_admin_id, approval_type_id]):
                        raise ValueError(f"Lookup values not found for row {index + 2}")
                    
                    # Parse approval date
                    approval_date = await self._parse_approval_date(row["Approval start date"])
                    
                    # Parse boolean fields
                    product_auth = await self._parse_boolean_field(row["Product Authorization"])
                    marketing_status = await self._parse_boolean_field(row["Marketing status"])
                    is_active = await self._parse_boolean_field(row["Status"])
                    
                    if existing_product:
                        # Update existing product
                        existing_product.type_of_product = row["Type Of Product"]
                        existing_product.product_description = row["Product discription"]
                        existing_product.authorisation_no = row["Authorisation / Application Number"]
                        existing_product.country_of_authorisation_id = country_id
                        existing_product.name_of_holder = row["Name of Holder / Applicant"]
                        existing_product.form_of_admin_id = form_admin_id
                        existing_product.approval_start_date = approval_date
                        existing_product.route_of_administration_id = route_admin_id
                        existing_product.product_authorisation = product_auth
                        existing_product.marketing_status = marketing_status
                        existing_product.approval_type_id = approval_type_id
                        existing_product.is_active = is_active
                        existing_product.slug = row["Slug"]
                        existing_product.synonym = row.get("synonym")
                        existing_product.client_id = row.get("client_id")
                        existing_product.updated_by = user_id
                        
                        company_products_updated += 1
                    else:
                        # Create new product
                        new_product = CompanyProduct(
                            type_of_product=row["Type Of Product"],
                            product_description=row["Product discription"],
                            authorisation_no=row["Authorisation / Application Number"],
                            country_of_authorisation_id=country_id,
                            name_of_holder=row["Name of Holder / Applicant"],
                            form_of_admin_id=form_admin_id,
                            approval_start_date=approval_date,
                            route_of_administration_id=route_admin_id,
                            product_authorisation=product_auth,
                            marketing_status=marketing_status,
                            approval_type_id=approval_type_id,
                            is_active=is_active,
                            slug=row["Slug"],
                            product_id=row["Product Id"],
                            synonym=row.get("synonym"),
                            client_id=row.get("client_id"),
                            created_by=user_id,
                            updated_by=user_id
                        )
                        
                        self.session.add(new_product)
                        company_products_created += 1
                
                except Exception as e:
                    company_products_errors.append(f"Row {index + 2}: {str(e)}")
                    logger.error(f"Error processing company product row {index + 2}: {str(e)}")
            
            # Process active substances
            active_substances_created = 0
            active_substances_updated = 0
            active_substances_errors = []
            
            for index, row in active_substances_df.iterrows():
                try:
                    # Check if active substance already exists
                    existing_substance = await self.session.scalar(
                        select(ActiveSubstance).where(
                            and_(
                                ActiveSubstance.ingredient_name == row["Active ingrediant"],
                                ActiveSubstance.term_id == row["TermID"],
                                ActiveSubstance.strength_value == str(row["Strength (number)"])
                            )
                        )
                    )
                    
                    # Find strength unit lookup value
                    strength_unit_id = await self._find_lookup_value_by_name(row["Strength (unit)"], "strength_unit")
                    
                    if not strength_unit_id:
                        raise ValueError(f"Strength unit lookup value not found for row {index + 2}")
                    
                    if existing_substance:
                        # Update existing substance
                        existing_substance.term_version_date_number = row["TermID Version Date/Number"]
                        existing_substance.strength_unit_id = strength_unit_id
                        existing_substance.company_product_slug = row["company_product_slug"]
                        existing_substance.updated_by = user_id
                        
                        active_substances_updated += 1
                    else:
                        # Create new substance
                        new_substance = ActiveSubstance(
                            ingredient_name=row["Active ingrediant"],
                            term_id=row["TermID"],
                            term_version_date_number=row["TermID Version Date/Number"],
                            strength_value=str(row["Strength (number)"]),
                            strength_unit_id=strength_unit_id,
                            company_product_slug=row["company_product_slug"],
                            slug=generate_slug(f"{row['Active ingrediant']}-{row['TermID']}-{row['Strength (number)']}"),
                            created_by=user_id,
                            updated_by=user_id
                        )
                        
                        self.session.add(new_substance)
                        active_substances_created += 1
                
                except Exception as e:
                    active_substances_errors.append(f"Row {index + 2}: {str(e)}")
                    logger.error(f"Error processing active substance row {index + 2}: {str(e)}")
            
            # Commit all changes
            await self.session.commit()
            
            # Create summary
            summary = {
                "company_products": {
                    "created": company_products_created,
                    "updated": company_products_updated,
                    "errors": company_products_errors
                },
                "active_substances": {
                    "created": active_substances_created,
                    "updated": active_substances_updated,
                    "errors": active_substances_errors
                },
                "total_processed": len(company_products_df) + len(active_substances_df),
                "total_successful": (company_products_created + company_products_updated + 
                                   active_substances_created + active_substances_updated)
            }
            
            return summary
            
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Excel import failed: {str(e)}")
            raise ValueError(f"Excel import failed: {str(e)}")

    async def _create_active_substance_links(
        self,
        company_product_id: str,
        active_substance_ids: list[str],
        user_id: str
    ) -> None:
        """
        Create links between company product and active substances.

        Args:
            company_product_id: The company product ID
            active_substance_ids: List of active substance IDs
            user_id: ID of the user creating the links
        """
        for active_substance_id in active_substance_ids:
            link = CompanyProductActiveSubstanceLink(
                company_product_id=company_product_id,
                active_substance_id=active_substance_id,
                created_by=user_id,
                updated_by=user_id
            )
            self.session.add(link)

    async def _update_active_substance_links(
        self,
        company_product_id: str,
        active_substance_ids: list[str],
        user_id: str
    ) -> None:
        """
        Update links between company product and active substances.

        Args:
            company_product_id: The company product ID
            active_substance_ids: List of active substance IDs
            user_id: ID of the user updating the links
        """
        # Remove existing links
        await self.session.execute(
            delete(CompanyProductActiveSubstanceLink).where(
                CompanyProductActiveSubstanceLink.company_product_id == company_product_id
            )
        )
        
        # Create new links
        await self._create_active_substance_links(company_product_id, active_substance_ids, user_id)

    async def create_company_product(
        self,
        type_of_product: str,
        product_description: str,
        authorisation_no: str,
        country_of_authorisation_id: str,
        name_of_holder: str,
        form_of_admin_id: str,
        approval_start_date: str,
        route_of_administration_id: str,
        product_authorisation: bool,
        marketing_status: bool,
        approval_type_id: str,
        active_substance_ids: list[str],
        product_id: str = None,
        slug: str = None,
        synonym: str = None,
        client_id: str = None,
        user_id: str = None
    ) -> CompanyProduct:
        """
        Create a new company product.

        Args:
            type_of_product: The company product's type of product
            product_description: The company product's product description
            authorisation_no: The company product's authorisation number
            country_of_authorisation_id: The company product's country of authorisation ID
            name_of_holder: The company product's name of holder
            form_of_admin_id: The company product's form of admin ID
            approval_start_date: The company product's approval start date
            route_of_administration_id: The company product's route of administration ID
            product_authorisation: The company product's product authorisation status
            marketing_status: The company product's marketing status
            approval_type_id: The company product's approval type ID
            active_substance_ids: List of active substance IDs to associate
            user_id: ID of the user creating the company product

        Returns:
            The created CompanyProduct object

        Raises:
            Various validation errors if validation fails
        """
        # Validate lookup values
        await self._validate_lookup_value(country_of_authorisation_id, "country_of_authorisation")
        await self._validate_lookup_value(form_of_admin_id, "form_of_admin")
        await self._validate_lookup_value(route_of_administration_id, "route_of_administration")
        await self._validate_lookup_value(approval_type_id, "approval_type")
        
        # Validate active substances
        await self._validate_active_substances(active_substance_ids)
        
        # Check for duplicate authorisation number
        await self._check_duplicate_authorisation_number(authorisation_no)
        
        # Check for duplicate product ID if provided
        if product_id:
            await self._check_duplicate_product_id(product_id)
        
        # Generate slug if not provided
        if not slug:
            slug = await self._generate_unique_slug(type_of_product, product_description, authorisation_no)
        
        # Parse approval start date
        try:
            parsed_date = datetime.strptime(approval_start_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Invalid date format. Use YYYY-MM-DD")
        
        # Create company product
        company_product = CompanyProduct(
            type_of_product=CompanyProductType(type_of_product),
            product_description=product_description,
            authorisation_no=authorisation_no,
            country_of_authorisation_id=country_of_authorisation_id,
            name_of_holder=name_of_holder,
            form_of_admin_id=form_of_admin_id,
            approval_start_date=parsed_date,
            route_of_administration_id=route_of_administration_id,
            product_authorisation=product_authorisation,
            marketing_status=marketing_status,
            approval_type_id=approval_type_id,
            slug=slug,
            product_id=product_id or f"PROD-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            synonym=synonym,
            client_id=client_id,
            created_by=user_id,
            updated_by=user_id
        )
        
        self.session.add(company_product)
        await self.session.flush()
        await self.session.refresh(company_product)
        
        # Create active substance links
        await self._create_active_substance_links(company_product.id, active_substance_ids, user_id)
        
        return company_product

    async def get_company_product_by_id(self, company_product_id: str) -> CompanyProductBaseResponse:
        """
        Get a company product by ID.

        Args:
            company_product_id: The company product's ID

        Returns:
            The CompanyProduct object

        Raises:
            CompanyProductNotFoundError: If the company product is not found
        """
        company_product = await self.session.scalar(
            select(CompanyProduct)
            .options(
                selectinload(CompanyProduct.country_of_authorisation),
                selectinload(CompanyProduct.form_of_admin),
                selectinload(CompanyProduct.route_of_administration),
                selectinload(CompanyProduct.approval_type),
                selectinload(CompanyProduct.active_substances).selectinload(ActiveSubstance.strength_unit)
            )
            .where(CompanyProduct.id == company_product_id)
        )
        
        if not company_product:
            raise CompanyProductNotFoundError()
        
        # Build active substances response
        active_substances = []
        for substance in company_product.active_substances:
            active_substances.append(CompanyProductActiveSubstanceResponse(
                id=substance.id,
                ingredient_name=substance.ingredient_name,
                term_id=substance.term_id,
                strength_value=substance.strength_value,
                strength_unit=CompanyProductLookupResponse(
                    id=substance.strength_unit.id,
                    name=substance.strength_unit.name
                ),
                slug=substance.slug
            ))
        
        return CompanyProductBaseResponse(
            id=company_product.id,
            type_of_product=company_product.type_of_product.value,
            product_description=company_product.product_description,
            authorisation_no=company_product.authorisation_no,
            country_of_authorisation=CompanyProductLookupResponse(
                id=company_product.country_of_authorisation.id,
                name=company_product.country_of_authorisation.name
            ),
            name_of_holder=company_product.name_of_holder,
            form_of_admin=CompanyProductLookupResponse(
                id=company_product.form_of_admin.id,
                name=company_product.form_of_admin.name
            ),
            approval_start_date=company_product.approval_start_date,
            route_of_administration=CompanyProductLookupResponse(
                id=company_product.route_of_administration.id,
                name=company_product.route_of_administration.name
            ),
            product_authorisation=company_product.product_authorisation,
            marketing_status=company_product.marketing_status,
            approval_type=CompanyProductLookupResponse(
                id=company_product.approval_type.id,
                name=company_product.approval_type.name
            ),
            slug=company_product.slug,
            is_active=company_product.is_active,
            active_substances=active_substances
        )

    async def get_company_products(
        self,
        params: PaginationParams,
        is_active: Optional[bool] = None,
        type_of_product: Optional[str] = None,
        product_description: Optional[str] = None,
        authorisation_no: Optional[str] = None,
        country_of_authorisation_id: Optional[str] = None,
        form_of_admin_id: Optional[str] = None,
        route_of_administration_id: Optional[str] = None,
        approval_type_id: Optional[str] = None,
        order_by: Optional[CompanyProductSortBy] = None,
    ) -> Page[CompanyProductBaseResponse]:
        """
        Get paginated list of company products with optional filters.

        Args:
            params: Pagination parameters
            is_active: Filter by active status
            type_of_product: Filter by product type
            product_description: Filter by product description
            authorisation_no: Filter by authorisation number
            country_of_authorisation_id: Filter by country of authorisation
            form_of_admin_id: Filter by form of admin
            route_of_administration_id: Filter by route of administration
            approval_type_id: Filter by approval type
            order_by: Order by field
        Returns:
            Paginated list of CompanyProduct objects
        """
        query = select(CompanyProduct).options(
            selectinload(CompanyProduct.country_of_authorisation),
            selectinload(CompanyProduct.form_of_admin),
            selectinload(CompanyProduct.route_of_administration),
            selectinload(CompanyProduct.approval_type),
            selectinload(CompanyProduct.active_substances).selectinload(ActiveSubstance.strength_unit)
        )
        
        # Apply filters
        if is_active is not None:
            query = query.where(CompanyProduct.is_active == is_active)
        if type_of_product:
            query = query.where(CompanyProduct.type_of_product == CompanyProductType(type_of_product))
        if product_description:
            query = query.where(CompanyProduct.product_description.ilike(f"%{product_description}%"))
        if authorisation_no:
            query = query.where(CompanyProduct.authorisation_no.ilike(f"%{authorisation_no}%"))
        if country_of_authorisation_id:
            query = query.where(CompanyProduct.country_of_authorisation_id == country_of_authorisation_id)
        if form_of_admin_id:
            query = query.where(CompanyProduct.form_of_admin_id == form_of_admin_id)
        if route_of_administration_id:
            query = query.where(CompanyProduct.route_of_administration_id == route_of_administration_id)
        if approval_type_id:
            query = query.where(CompanyProduct.approval_type_id == approval_type_id)

        sort_options = {
            CompanyProductSortBy.TYPE_OF_PRODUCT_ASC: CompanyProduct.type_of_product.asc(),
            CompanyProductSortBy.TYPE_OF_PRODUCT_DESC: CompanyProduct.type_of_product.desc(),
            CompanyProductSortBy.PRODUCT_DESCRIPTION_ASC: CompanyProduct.product_description.asc(),
            CompanyProductSortBy.PRODUCT_DESCRIPTION_DESC: CompanyProduct.product_description.desc(),
            CompanyProductSortBy.IS_ACTIVE_ASC: CompanyProduct.is_active.asc(),
            CompanyProductSortBy.IS_ACTIVE_DESC: CompanyProduct.is_active.desc(),
            CompanyProductSortBy.AUTHORISATION_NO_ASC: CompanyProduct.authorisation_no.asc(),
            CompanyProductSortBy.AUTHORISATION_NO_DESC: CompanyProduct.authorisation_no.desc(),
            CompanyProductSortBy.COUNTRY_OF_AUTHORISATION_ASC: CompanyProduct.country_of_authorisation_id.asc(),
            CompanyProductSortBy.COUNTRY_OF_AUTHORISATION_DESC: CompanyProduct.country_of_authorisation_id.desc(),
            CompanyProductSortBy.FORM_OF_ADMIN_ASC: CompanyProduct.form_of_admin_id.asc(),
            CompanyProductSortBy.FORM_OF_ADMIN_DESC: CompanyProduct.form_of_admin_id.desc(),
        }

        sort_order = sort_options.get(order_by, CompanyProduct.created_at.desc())
        query = query.order_by(sort_order)

        page = await paginate(self.session, query, params)
        
        # Convert to response models
        response_items = []
        for item in page.items:
            # Build active substances response
            active_substances = []
            for substance in item.active_substances:
                active_substances.append(CompanyProductActiveSubstanceResponse(
                    id=substance.id,
                    ingredient_name=substance.ingredient_name,
                    term_id=substance.term_id,
                    strength_value=substance.strength_value,
                    strength_unit=CompanyProductLookupResponse(
                        id=substance.strength_unit.id,
                        name=substance.strength_unit.name
                    ),
                    slug=substance.slug
                ))
            
            response_item = CompanyProductBaseResponse(
                id=item.id,
                type_of_product=item.type_of_product.value,
                product_description=item.product_description,
                authorisation_no=item.authorisation_no,
                country_of_authorisation=CompanyProductLookupResponse(
                    id=item.country_of_authorisation.id,
                    name=item.country_of_authorisation.name
                ),
                name_of_holder=item.name_of_holder,
                form_of_admin=CompanyProductLookupResponse(
                    id=item.form_of_admin.id,
                    name=item.form_of_admin.name
                ),
                approval_start_date=item.approval_start_date,
                route_of_administration=CompanyProductLookupResponse(
                    id=item.route_of_administration.id,
                    name=item.route_of_administration.name
                ),
                product_authorisation=item.product_authorisation,
                marketing_status=item.marketing_status,
                approval_type=CompanyProductLookupResponse(
                    id=item.approval_type.id,
                    name=item.approval_type.name
                ),
                slug=item.slug,
                is_active=item.is_active,
                active_substances=active_substances
            )
            response_items.append(response_item)

        page.items = response_items

        return page

    async def update_company_product(
        self,
        company_product_id: str,
        type_of_product: Optional[str] = None,
        product_description: Optional[str] = None,
        authorisation_no: Optional[str] = None,
        country_of_authorisation_id: Optional[str] = None,
        name_of_holder: Optional[str] = None,
        form_of_admin_id: Optional[str] = None,
        approval_start_date: Optional[str] = None,
        route_of_administration_id: Optional[str] = None,
        product_authorisation: Optional[bool] = None,
        marketing_status: Optional[bool] = None,
        approval_type_id: Optional[str] = None,
        active_substance_ids: Optional[list[str]] = None,
        user_id: str = None
    ) -> CompanyProduct:
        """
        Update a company product.

        Args:
            company_product_id: The company product's ID
            type_of_product: New product type (optional)
            product_description: New product description (optional)
            authorisation_no: New authorisation number (optional)
            country_of_authorisation_id: New country of authorisation ID (optional)
            name_of_holder: New name of holder (optional)
            form_of_admin_id: New form of admin ID (optional)
            approval_start_date: New approval start date (optional)
            route_of_administration_id: New route of administration ID (optional)
            product_authorisation: New product authorisation status (optional)
            marketing_status: New marketing status (optional)
            approval_type_id: New approval type ID (optional)
            active_substance_ids: New list of active substance IDs (optional)
            user_id: ID of the user updating the company product

        Returns:
            The updated CompanyProduct object

        Raises:
            CompanyProductNotFoundError: If the company product is not found
            Various validation errors if validation fails
        """
        company_product = await self.session.scalar(
            select(CompanyProduct)
            .options(
                selectinload(CompanyProduct.country_of_authorisation),
                selectinload(CompanyProduct.form_of_admin),
                selectinload(CompanyProduct.route_of_administration),
                selectinload(CompanyProduct.approval_type)
            )
            .where(CompanyProduct.id == company_product_id)
        )
        if not company_product:
            raise CompanyProductNotFoundError()
        
        # Validate lookup values if being updated
        if country_of_authorisation_id:
            await self._validate_lookup_value(country_of_authorisation_id, "country_of_authorisation")
        if form_of_admin_id:
            await self._validate_lookup_value(form_of_admin_id, "form_of_admin")
        if route_of_administration_id:
            await self._validate_lookup_value(route_of_administration_id, "route_of_administration")
        if approval_type_id:
            await self._validate_lookup_value(approval_type_id, "approval_type")
        
        # Validate active substances if being updated
        if active_substance_ids is not None:
            await self._validate_active_substances(active_substance_ids)
        
        # Check for duplicate authorisation number if being updated
        if authorisation_no:
            await self._check_duplicate_authorisation_number(authorisation_no, company_product_id)
        
        # Update fields
        if type_of_product is not None:
            company_product.type_of_product = CompanyProductType(type_of_product)
        if product_description is not None:
            company_product.product_description = product_description
        if authorisation_no is not None:
            company_product.authorisation_no = authorisation_no
        if country_of_authorisation_id is not None:
            company_product.country_of_authorisation_id = country_of_authorisation_id
        if name_of_holder is not None:
            company_product.name_of_holder = name_of_holder
        if form_of_admin_id is not None:
            company_product.form_of_admin_id = form_of_admin_id
        if approval_start_date is not None:
            try:
                parsed_date = datetime.strptime(approval_start_date, "%Y-%m-%d")
                company_product.approval_start_date = parsed_date
            except ValueError:
                raise ValueError("Invalid date format. Use YYYY-MM-DD")
        if route_of_administration_id is not None:
            company_product.route_of_administration_id = route_of_administration_id
        if product_authorisation is not None:
            company_product.product_authorisation = product_authorisation
        if marketing_status is not None:
            company_product.marketing_status = marketing_status
        if approval_type_id is not None:
            company_product.approval_type_id = approval_type_id
        
        # Regenerate slug if any of the slug components changed
        if any([type_of_product, product_description, authorisation_no]):
            company_product.slug = await self._generate_unique_slug(
                company_product.type_of_product.value,
                company_product.product_description,
                company_product.authorisation_no,
            )
        
        company_product.updated_by = user_id
        
        # Update active substance links if provided
        if active_substance_ids is not None:
            await self._update_active_substance_links(company_product.id, active_substance_ids, user_id)
        
        await self.session.flush()
        await self.session.refresh(company_product)
        
        return company_product

    async def update_company_product_status(
        self,
        company_product_id: str,
        user_id: str = None
    ) -> CompanyProductStatusResponse:
        """
        Update the active status of a company product.

        Args:
            company_product_id: The company product's ID
            user_id: ID of the user updating the status

        Returns:
            The updated CompanyProduct object

        Raises:
            CompanyProductNotFoundError: If the company product is not found
        """
        company_product = await self.session.scalar(
            select(CompanyProduct)
            .options(
                selectinload(CompanyProduct.country_of_authorisation),
                selectinload(CompanyProduct.form_of_admin),
                selectinload(CompanyProduct.route_of_administration),
                selectinload(CompanyProduct.approval_type)
            )
            .where(CompanyProduct.id == company_product_id)
        )
        if not company_product:
            raise CompanyProductNotFoundError()
        
        if company_product.is_active:
            company_product.is_active = False
        else:
            company_product.is_active = True

        company_product.updated_by = user_id
        
        await self.session.flush()
        await self.session.refresh(company_product)
        
        return CompanyProductStatusResponse(
            id=company_product.id,
            is_active=company_product.is_active,
            message=CompanyProductMessage.COMPANY_PRODUCT_STATUS_UPDATED
        )

    async def import_from_excel(self, file: UploadFile, user_id: str) -> dict:
        """
        Import company products and active substances from Excel file.

        Args:
            file: Excel file containing the data
            user_id: ID of the user performing the import

        Returns:
            Import summary with counts and any errors

        Raises:
            Various validation errors if import fails
        """
        try:
            # Read Excel file
            excel_file = pd.ExcelFile(file.file)
            required_sheets = ["Company Products", "Active Substances"]
            
            if not set(required_sheets).issubset(set(excel_file.sheet_names)):
                raise ValueError(f"Excel file must contain sheets: {', '.join(required_sheets)}")
            
            # Read company products sheet
            company_products_df = pd.read_excel(
                excel_file, 
                sheet_name="Company Products", 
                keep_default_na=False
            )
            
            if company_products_df.empty:
                raise ValueError("Company Products sheet is empty")
            
            # Read active substances sheet
            active_substances_df = pd.read_excel(
                excel_file, 
                sheet_name="Active Substances", 
                keep_default_na=False
            )
            
            if active_substances_df.empty:
                raise ValueError("Active Substances sheet is empty")
            
            # Validate required columns
            required_company_columns = [
                "Slug", "Product Id", "Type Of Product", "Product discription", 
                "Authorisation / Application Number", "Country of Authorisation / Application",
                "Name of Holder / Applicant", "Form of Admin", "Approval start date",
                "Route of Administration", "Product Authorization", "Marketing status",
                "Approval type", "Status"
            ]
            
            required_substance_columns = [
                "company_product_slug", "Active ingrediant", "TermID Version Date/Number",
                "TermID", "Strength (number)", "Strength (unit)"
            ]
            
            missing_company_cols = [col for col in required_company_columns if col not in company_products_df.columns]
            missing_substance_cols = [col for col in required_substance_columns if col not in active_substances_df.columns]
            
            if missing_company_cols:
                raise ValueError(f"Missing columns in Company Products sheet: {', '.join(missing_company_cols)}")
            
            if missing_substance_cols:
                raise ValueError(f"Missing columns in Active Substances sheet: {', '.join(missing_substance_cols)}")
            
            # Process company products
            company_products_created = 0
            company_products_updated = 0
            company_products_errors = []
            
            for index, row in company_products_df.iterrows():
                try:
                    # Check if product already exists by product_id
                    existing_product = await self.session.scalar(
                        select(CompanyProduct).where(CompanyProduct.product_id == row["Product Id"])
                    )
                    
                    # Find lookup values
                    country_id = await self._find_lookup_value_by_name(row["Country of Authorisation / Application"], "country")
                    form_admin_id = await self._find_lookup_value_by_name(row["Form of Admin"], "form_of_administration")
                    route_admin_id = await self._find_lookup_value_by_name(row["Route of Administration"], "route_of_administration")
                    approval_type_id = await self._find_lookup_value_by_name(row["Approval type"], "approval_type")
                    
                    if not all([country_id, form_admin_id, route_admin_id, approval_type_id]):
                        raise ValueError(f"Lookup values not found for row {index + 2}")
                    
                    # Parse approval date
                    approval_date = await self._parse_approval_date(row["Approval start date"])
                    
                    # Parse boolean fields
                    product_auth = await self._parse_boolean_field(row["Product Authorization"])
                    marketing_status = await self._parse_boolean_field(row["Marketing status"])
                    is_active = await self._parse_boolean_field(row["Status"])
                    
                    if existing_product:
                        # Update existing product
                        existing_product.type_of_product = row["Type Of Product"]
                        existing_product.product_description = row["Product discription"]
                        existing_product.authorisation_no = row["Authorisation / Application Number"]
                        existing_product.country_of_authorisation_id = country_id
                        existing_product.name_of_holder = row["Name of Holder / Applicant"]
                        existing_product.form_of_admin_id = form_admin_id
                        existing_product.approval_start_date = approval_date
                        existing_product.route_of_administration_id = route_admin_id
                        existing_product.product_authorisation = product_auth
                        existing_product.marketing_status = marketing_status
                        existing_product.approval_type_id = approval_type_id
                        existing_product.is_active = is_active
                        existing_product.slug = row["Slug"]
                        existing_product.synonym = row.get("synonym")
                        existing_product.client_id = row.get("client_id")
                        existing_product.updated_by = user_id
                        
                        company_products_updated += 1
                    else:
                        # Create new product
                        new_product = CompanyProduct(
                            type_of_product=row["Type Of Product"],
                            product_description=row["Product discription"],
                            authorisation_no=row["Authorisation / Application Number"],
                            country_of_authorisation_id=country_id,
                            name_of_holder=row["Name of Holder / Applicant"],
                            form_of_admin_id=form_admin_id,
                            approval_start_date=approval_date,
                            route_of_administration_id=route_admin_id,
                            product_authorisation=product_auth,
                            marketing_status=marketing_status,
                            approval_type_id=approval_type_id,
                            is_active=is_active,
                            slug=row["Slug"],
                            product_id=row["Product Id"],
                            synonym=row.get("synonym"),
                            client_id=row.get("client_id"),
                            created_by=user_id,
                            updated_by=user_id
                        )
                        
                        self.session.add(new_product)
                        company_products_created += 1
                
                except Exception as e:
                    company_products_errors.append(f"Row {index + 2}: {str(e)}")
                    logger.error(f"Error processing company product row {index + 2}: {str(e)}")
            
            # Process active substances
            active_substances_created = 0
            active_substances_updated = 0
            active_substances_errors = []
            
            for index, row in active_substances_df.iterrows():
                try:
                    # Check if active substance already exists
                    existing_substance = await self.session.scalar(
                        select(ActiveSubstance).where(
                            and_(
                                ActiveSubstance.ingredient_name == row["Active ingrediant"],
                                ActiveSubstance.term_id == row["TermID"],
                                ActiveSubstance.strength_value == str(row["Strength (number)"])
                            )
                        )
                    )
                    
                    # Find strength unit lookup value
                    strength_unit_id = await self._find_lookup_value_by_name(row["Strength (unit)"], "strength_unit")
                    
                    if not strength_unit_id:
                        raise ValueError(f"Strength unit lookup value not found for row {index + 2}")
                    
                    if existing_substance:
                        # Update existing substance
                        existing_substance.term_version_date_number = row["TermID Version Date/Number"]
                        existing_substance.strength_unit_id = strength_unit_id
                        existing_substance.company_product_slug = row["company_product_slug"]
                        existing_substance.updated_by = user_id
                        
                        active_substances_updated += 1
                    else:
                        # Create new substance
                        new_substance = ActiveSubstance(
                            ingredient_name=row["Active ingrediant"],
                            term_id=row["TermID"],
                            term_version_date_number=row["TermID Version Date/Number"],
                            strength_value=str(row["Strength (number)"]),
                            strength_unit_id=strength_unit_id,
                            company_product_slug=row["company_product_slug"],
                            slug=generate_slug(f"{row['Active ingrediant']}-{row['TermID']}-{row['Strength (number)']}"),
                            created_by=user_id,
                            updated_by=user_id
                        )
                        
                        self.session.add(new_substance)
                        active_substances_created += 1
                
                except Exception as e:
                    active_substances_errors.append(f"Row {index + 2}: {str(e)}")
                    logger.error(f"Error processing active substance row {index + 2}: {str(e)}")
            
            # Commit all changes
            await self.session.commit()
            
            # Create summary
            summary = {
                "company_products": {
                    "created": company_products_created,
                    "updated": company_products_updated,
                    "errors": company_products_errors
                },
                "active_substances": {
                    "created": active_substances_created,
                    "updated": active_substances_updated,
                    "errors": active_substances_errors
                },
                "total_processed": len(company_products_df) + len(active_substances_df),
                "total_successful": (company_products_created + company_products_updated + 
                                   active_substances_created + active_substances_updated)
            }
            
            return summary
            
        except Exception as e:
            await self.session.rollback()
            logger.error(f"Excel import failed: {str(e)}")
            raise ValueError(f"Excel import failed: {str(e)}")
