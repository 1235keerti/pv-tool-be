"""Services for Company Product."""

from datetime import datetime
from typing import Annotated, Optional

import pandas as pd
from fastapi import Depends, UploadFile
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from slugify import slugify
from sqlalchemy import and_, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from apps.clients.exceptions import ClientNotFoundError
from apps.clients.models.clients import Clients
from apps.company_product.constants import (
    ActiveSubstanceColumns,
    CompanyProductColumns,
    CompanyProductMessage,
    CompanyProductSortBy,
)
from apps.company_product.exception import EmptySheetException, InvalidSheetException
from apps.company_product.exceptions.company_product import (
    ActiveSubstanceNotActiveError,
    ActiveSubstanceNotFoundError,
    CompanyProductNotFoundError,
    DuplicateProductIdError,
    InvalidApprovalTypeError,
    InvalidBooleanFieldError,
    InvalidCountryOfAuthorisationError,
    InvalidDateFormatError,
    InvalidFormOfAdminError,
    InvalidLookupValueError,
    InvalidRouteOfAdministrationError,
    InvalidTypeOfProductError,
    MissingColumnsError,
    ProductIdNotFoundError,
)
from apps.company_product.models.active_substance import ActiveSubstance
from apps.company_product.models.company_product import (
    CompanyProduct,
    CompanyProductActiveSubstanceLink,
)
from apps.company_product.schemas.response import (
    CompanyProductActiveSubstanceResponse,
    CompanyProductBaseResponse,
    CompanyProductLookupResponse,
    CompanyProductStatusResponse,
)
from apps.master_modules.models.setup import LookupValuesModel
from constants.date_formats import DATE_ONLY
from core.db import db_session
from core.utils import logger
from core.utils.pagination import PaginationParams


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
                    LookupValuesModel.is_active == True,  # noqa: E712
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
            elif lookup_type == "type_of_product":
                raise InvalidTypeOfProductError()

    async def _validate_active_substances(
        self, active_substance_ids: list[str]
    ) -> None:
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
            and_(ActiveSubstance.id.in_(active_substance_ids))
        )
        active_substances = await self.session.scalars(query)
        active_substance_list = active_substances.all()

        if len(active_substance_list) != len(active_substance_ids):
            raise ActiveSubstanceNotFoundError()

        for active_substance in active_substance_list:
            if not active_substance.is_active:
                raise ActiveSubstanceNotActiveError()

    async def _generate_product_id(self, client_id: str) -> str:
        """
        Generate a product ID of format "Product-client_code-00000".

        Args:
            client_id: The client ID to use in the product ID

        Returns:
            A product ID of format "Product-client_code-00000"
        """
        client = await self.session.scalar(
            select(Clients).where(Clients.id == client_id)
        )
        if not client:
            raise ClientNotFoundError()

        # Find the highest existing product number for this client
        query = select(CompanyProduct.product_id).where(
            and_(
                CompanyProduct.client_id == client_id,
                CompanyProduct.product_id.like(f"Product-{client.code}-%"),
            )
        )

        existing_product_ids = await self.session.scalars(query)
        existing_numbers = []

        for product_id in existing_product_ids:
            try:
                # Extract the number part from "Product-client_code-00000"
                number_part = product_id.split("-")[-1]
                if number_part.isdigit():
                    existing_numbers.append(int(number_part))
            except (IndexError, ValueError):
                continue

        # Find the next available number
        if existing_numbers:
            next_number = max(existing_numbers) + 1
        else:
            next_number = 1

        # Format as 5-digit zero-padded number
        formatted_number = f"{next_number:05d}"

        return f"Product-{client.code}-{formatted_number}"

    async def _check_duplicate_product_id(
        self, product_id: str, company_product_id: str = None
    ) -> None:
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
            raise DuplicateProductIdError()

    async def _parse_approval_date(self, date_str: str) -> datetime:
        """
        Parse approval date in YYYY-MM-DD format.

        Args:
            date_str: Date string in various formats

        Returns:
            Parsed datetime object

        Raises:
            InvalidDateFormatError: If date cannot be parsed
        """
        try:
            return datetime.strptime(date_str, DATE_ONLY)
        except ValueError:
            raise InvalidDateFormatError()

    async def _generate_slug(self, product_description: str, product_id: str) -> str:
        """
        Generate a unique slug for the company product.

        Args:
            product_description: The product description
            product_id: The product ID

        Returns:
            A unique slug for the company product
        """
        return slugify(f"{product_description}-{product_id}")

    async def _find_lookup_value_by_name(self, name: str) -> Optional[str]:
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
                    LookupValuesModel.is_active == True,  # noqa: E712
                )
            )
        )
        return lookup_value.id if lookup_value else None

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
            return value in ["yes", "true", "1", "active"]

        return False

    async def _validate_company_products(self, df: pd.DataFrame) -> None:
        """Validate company products data.

        Args:
            df: Company products dataframe

        Raises:
            DuplicateProductIdError: If duplicate product ID is found
            InvalidBooleanFieldError: If boolean field is invalid
        """
        product_ids = set()

        for index, row in df.iterrows():
            row_num = index + 2  # Excel row number (1-based + header)

            # Check for duplicate product IDs
            product_id = row[CompanyProductColumns.PRODUCT_ID]
            if product_id in product_ids:
                raise DuplicateProductIdError()

            product_ids.add(product_id)

            # Check Product Authorization and Marketing status values
            for field in [
                CompanyProductColumns.PRODUCT_AUTHORIZATION,
                CompanyProductColumns.MARKETING_STATUS,
            ]:
                value = str(row[field]).strip().lower()
                if value not in ["yes", "no"]:
                    raise InvalidBooleanFieldError()

    async def import_from_excel(
        self, file: UploadFile, user_id: str, client_id: str
    ) -> dict:
        """
        Import company products and active substances from Excel file.
        Uses upsert functionality to handle updates and inserts efficiently.
        """
        try:
            # Read Excel file
            excel_file = pd.ExcelFile(file.file)
            required_sheets = ["Company Products", "Active Substances"]

            if not set(required_sheets).issubset(set(excel_file.sheet_names)):
                raise InvalidSheetException

            # Read company products sheet
            company_products_df = pd.read_excel(
                excel_file, sheet_name="Company Products", keep_default_na=False
            )

            if company_products_df.empty:
                raise EmptySheetException

            # Read active substances sheet
            active_substances_df = pd.read_excel(
                excel_file, sheet_name="Active Substances", keep_default_na=False
            )

            missing_company_cols = [
                col
                for col in CompanyProductColumns
                if col not in company_products_df.columns
            ]
            missing_substance_cols = [
                col
                for col in ActiveSubstanceColumns
                if col not in active_substances_df.columns
            ]

            if missing_company_cols:
                raise MissingColumnsError()

            if missing_substance_cols:
                raise MissingColumnsError()

            # Validate data in company products sheet
            await self._validate_company_products(company_products_df)

            # Store mappings for linking
            product_slug_to_id = {}
            substance_mappings = {}

            # Process company products
            company_products_created = 0
            company_products_updated = 0
            company_products_errors = []

            for index, excel_row in company_products_df.iterrows():
                try:
                    # Convert authorisation number to string
                    auth_no = str(excel_row[CompanyProductColumns.AUTHORISATION_NUMBER])

                    # Find lookup values
                    country_id = await self._find_lookup_value_by_name(
                        excel_row[CompanyProductColumns.COUNTRY_OF_AUTHORISATION]
                    )
                    form_admin_id = await self._find_lookup_value_by_name(
                        excel_row[CompanyProductColumns.FORM_OF_ADMIN]
                    )
                    route_admin_id = await self._find_lookup_value_by_name(
                        excel_row[CompanyProductColumns.ROUTE_OF_ADMINISTRATION]
                    )
                    approval_type_id = await self._find_lookup_value_by_name(
                        excel_row[CompanyProductColumns.APPROVAL_TYPE]
                    )
                    type_of_product_id = await self._find_lookup_value_by_name(
                        excel_row[CompanyProductColumns.TYPE_OF_PRODUCT]
                    )

                    if not all(
                        [
                            country_id,
                            form_admin_id,
                            route_admin_id,
                            approval_type_id,
                            type_of_product_id,
                        ]
                    ):
                        raise InvalidLookupValueError()

                    # Parse approval date and boolean fields
                    approval_date = await self._parse_approval_date(
                        excel_row[CompanyProductColumns.APPROVAL_START_DATE]
                    )
                    product_auth = await self._parse_boolean_field(
                        excel_row[CompanyProductColumns.PRODUCT_AUTHORIZATION]
                    )
                    marketing_status = await self._parse_boolean_field(
                        excel_row[CompanyProductColumns.MARKETING_STATUS]
                    )
                    is_active = await self._parse_boolean_field(
                        excel_row[CompanyProductColumns.STATUS]
                    )

                    # Generate product_id if not provided in Excel
                    product_id = excel_row.get(CompanyProductColumns.PRODUCT_ID)
                    if not product_id:
                        raise ProductIdNotFoundError()

                    # Prepare values for upsert
                    values = {
                        "type_of_product": type_of_product_id,
                        "product_description": excel_row[
                            CompanyProductColumns.PRODUCT_DESCRIPTION
                        ],
                        "authorisation_no": auth_no,
                        "country_of_authorisation_id": country_id,
                        "name_of_holder": excel_row[
                            CompanyProductColumns.NAME_OF_HOLDER
                        ],
                        "form_of_admin_id": form_admin_id,
                        "approval_start_date": approval_date,
                        "route_of_administration_id": route_admin_id,
                        "product_authorisation": product_auth,
                        "marketing_status": marketing_status,
                        "approval_type_id": approval_type_id,
                        "is_active": is_active,
                        "slug": await self._generate_slug(
                            excel_row[CompanyProductColumns.PRODUCT_DESCRIPTION],
                            product_id,
                        ),
                        "product_id": product_id,
                        "synonym": excel_row.get(CompanyProductColumns.SYNONYM),
                        "client_id": client_id,
                        "created_by": user_id,
                        "updated_by": user_id,
                    }

                    # Perform upsert for company products
                    stmt = pg_insert(CompanyProduct).values(values)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["product_id"], set_=values
                    ).returning(
                        CompanyProduct
                    )  # Return the full model

                    result = await self.session.execute(stmt)
                    row = result.fetchone()
                    await self.session.flush()

                    if row:
                        # row[0] is the full CompanyProduct instance
                        product = row[0]
                        product_slug_to_id[
                            excel_row.get(CompanyProductColumns.SLUG)
                        ] = product.id
                        # Check if this was an insert or update based on the returned data
                        existing = await self.session.scalar(
                            select(CompanyProduct).where(
                                CompanyProduct.id == product.id
                            )
                        )
                        if existing:
                            company_products_updated += 1
                        else:
                            company_products_created += 1

                except Exception as e:
                    company_products_errors.append(f"Row {index + 2}: {str(e)}")
                    logger.error(
                        f"Error processing company product row {index + 2}: {str(e)}",
                        exc_info=True,
                    )

            # Process active substances
            active_substances_created = 0
            active_substances_updated = 0
            active_substances_errors = []

            for index, row in active_substances_df.iterrows():
                try:
                    # Convert numeric values to strings
                    strength_value = str(row[ActiveSubstanceColumns.STRENGTH_NUMBER])
                    term_id = str(row[ActiveSubstanceColumns.TERM_ID])
                    term_version_date_number = str(
                        row[ActiveSubstanceColumns.TERM_ID_VERSION_DATE_NUMBER]
                    )
                    product_slug = row[
                        ActiveSubstanceColumns.COMPANY_PRODUCT_SLUG
                    ]  # Get product slug from Excel

                    # Find strength unit lookup value
                    strength_unit_id = await self._find_lookup_value_by_name(
                        row[ActiveSubstanceColumns.STRENGTH_UNIT]
                    )

                    if not strength_unit_id:
                        raise InvalidLookupValueError()

                    # Prepare values for upsert
                    client_code = await self.session.scalar(
                        select(Clients.code).where(Clients.id == client_id)
                    )
                    values = {
                        "ingredient_name": row[
                            ActiveSubstanceColumns.ACTIVE_INGREDIENTS
                        ],
                        "term_id": term_id,
                        "term_version_date_number": term_version_date_number,
                        "strength_value": strength_value,
                        "strength_unit_id": strength_unit_id,
                        "slug": slugify(
                            f"{row[ActiveSubstanceColumns.ACTIVE_INGREDIENTS]}-{term_id}-{strength_value}-{row[ActiveSubstanceColumns.STRENGTH_UNIT]}-{client_code.upper()}"
                        ),
                        "client_id": client_id,
                        "created_by": user_id,
                        "updated_by": user_id,
                    }

                    # Perform upsert for active substances
                    stmt = pg_insert(ActiveSubstance).values(values)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["slug"], set_=values
                    ).returning(
                        ActiveSubstance
                    )  # Return the full model

                    result = await self.session.execute(stmt)
                    row_result = result.fetchone()
                    await self.session.flush()

                    if row_result:
                        # row_result[0] is the full ActiveSubstance instance
                        substance = row_result[0]
                        if product_slug not in substance_mappings:
                            substance_mappings[product_slug] = []
                        substance_mappings[product_slug].append(substance.id)

                        # Check if this was an insert or update based on the returned data
                        existing = await self.session.scalar(
                            select(ActiveSubstance).where(
                                ActiveSubstance.id == substance.id
                            )
                        )
                        if existing:
                            active_substances_updated += 1
                        else:
                            active_substances_created += 1

                except Exception as e:
                    active_substances_errors.append(f"Row {index + 2}: {str(e)}")
                    logger.error(
                        f"Error processing active substance row {index + 2}: {str(e)}"
                    )

            # Create links between products and substances
            for product_slug, substance_ids in substance_mappings.items():
                if product_slug in product_slug_to_id:
                    try:
                        await self._manage_active_substance_links(
                            company_product_id=product_slug_to_id[product_slug],
                            active_substance_ids=substance_ids,
                            user_id=user_id,
                            is_update=True,
                        )
                    except Exception as e:
                        logger.error(
                            f"Error creating product-substance links for {product_slug}: {str(e)}"
                        )

            # Commit all changes
            await self.session.commit()

            # Create summary
            summary = {
                "company_products": {
                    "created": company_products_created,
                    "updated": company_products_updated,
                    "errors": company_products_errors,
                },
                "active_substances": {
                    "created": active_substances_created,
                    "updated": active_substances_updated,
                    "errors": active_substances_errors,
                },
                "total_processed": len(company_products_df) + len(active_substances_df),
                "total_successful": (
                    company_products_created
                    + company_products_updated
                    + active_substances_created
                    + active_substances_updated
                ),
            }

            return summary

        except Exception as e:
            await self.session.rollback()
            logger.error(f"Excel import failed: {str(e)}")
            raise InvalidSheetException(message=e.message)

    async def _manage_active_substance_links(
        self,
        company_product_id: str,
        active_substance_ids: list[str],
        user_id: str,
        is_update: bool = False,
    ) -> None:
        """
        Create or update links between company product and active substances.

        For create: Creates all links present in active_substance_ids
        For update:
        - Updates existing links (updated_at, updated_by)
        - Creates new links for incoming IDs not in existing links
        - Removes links for existing IDs not in incoming list

        Args:
            company_product_id: The company product ID
            active_substance_ids: List of active substance IDs
            user_id: ID of the user creating/updating the links
            is_update: Boolean flag to indicate if this is an update operation
        """
        if not is_update:
            # Create mode: Create all links directly
            for active_substance_id in active_substance_ids:
                link = CompanyProductActiveSubstanceLink(
                    company_product_id=company_product_id,
                    active_substance_id=active_substance_id,
                    created_by=user_id,
                    updated_by=user_id,
                )
                self.session.add(link)
            return

        # Update mode: Handle existing, new, and removed links
        # Get existing links for this product
        existing_links_query = select(CompanyProductActiveSubstanceLink).where(
            CompanyProductActiveSubstanceLink.company_product_id == company_product_id
        )
        result = await self.session.execute(existing_links_query)
        existing_links = result.scalars().all()

        # Create sets for efficient lookup
        existing_active_substance_ids = {
            link.active_substance_id for link in existing_links
        }
        incoming_active_substance_ids = set(active_substance_ids)

        # Update existing links that are in the incoming list
        for active_substance_id in incoming_active_substance_ids:
            if active_substance_id in existing_active_substance_ids:
                # Update existing link's timestamp
                update_query = (
                    update(CompanyProductActiveSubstanceLink)
                    .where(
                        and_(
                            CompanyProductActiveSubstanceLink.company_product_id
                            == company_product_id,
                            CompanyProductActiveSubstanceLink.active_substance_id
                            == active_substance_id,
                        )
                    )
                    .values(updated_at=datetime.now(), updated_by=user_id)
                )
                await self.session.execute(update_query)

        # Create new links for incoming IDs not in existing links
        for active_substance_id in incoming_active_substance_ids:
            if active_substance_id not in existing_active_substance_ids:
                link = CompanyProductActiveSubstanceLink(
                    company_product_id=company_product_id,
                    active_substance_id=active_substance_id,
                    created_by=user_id,
                    updated_by=user_id,
                )
                self.session.add(link)

        # Remove links for existing IDs not in incoming list
        for active_substance_id in existing_active_substance_ids:
            if active_substance_id not in incoming_active_substance_ids:
                delete_query = delete(CompanyProductActiveSubstanceLink).where(
                    and_(
                        CompanyProductActiveSubstanceLink.company_product_id
                        == company_product_id,
                        CompanyProductActiveSubstanceLink.active_substance_id
                        == active_substance_id,
                    )
                )
                await self.session.execute(delete_query)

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
        synonym: str,
        client_id: str,
        user_id: str,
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
            synonym: The company product's synonym
            active_substance_ids: List of active substance IDs to associate
            user_id: ID of the user creating the company product
            client_id: ID of the client creating the company product

        Returns:
            The created CompanyProduct object

        Raises:
            Various validation errors if validation fails
        """
        # Validate lookup values
        await self._validate_lookup_value(type_of_product, "type_of_product")
        await self._validate_lookup_value(
            country_of_authorisation_id, "country_of_authorisation"
        )
        await self._validate_lookup_value(form_of_admin_id, "form_of_admin")
        await self._validate_lookup_value(
            route_of_administration_id, "route_of_administration"
        )
        await self._validate_lookup_value(approval_type_id, "approval_type")

        # Validate active substances
        await self._validate_active_substances(active_substance_ids)

        # Generate product ID
        product_id = await self._generate_product_id(client_id)

        # Generate slug
        slug = await self._generate_slug(product_description, product_id)

        # Parse approval start date
        try:
            parsed_date = datetime.strptime(approval_start_date, DATE_ONLY)
        except ValueError:
            raise InvalidDateFormatError()

        # Create company product
        company_product = CompanyProduct(
            type_of_product=type_of_product,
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
            product_id=product_id,
            synonym=synonym,
            client_id=client_id,
            created_by=user_id,
            updated_by=user_id,
        )

        self.session.add(company_product)
        await self.session.flush()
        await self.session.refresh(company_product)

        # Create active substance links
        await self._manage_active_substance_links(
            company_product.id, active_substance_ids, user_id
        )

        return company_product

    async def get_company_product_by_id(
        self, company_product_id: str, client_id: Optional[str] = None
    ) -> CompanyProductBaseResponse:
        """
        Get a single company product by ID (with lookups and active substances).
        """

        stmt = (
            select(CompanyProduct)
            .options(
                load_only(
                    CompanyProduct.id,
                    CompanyProduct.type_of_product,
                    CompanyProduct.product_description,
                    CompanyProduct.product_id,
                    CompanyProduct.authorisation_no,
                    CompanyProduct.country_of_authorisation_id,
                    CompanyProduct.name_of_holder,
                    CompanyProduct.form_of_admin_id,
                    CompanyProduct.approval_start_date,
                    CompanyProduct.route_of_administration_id,
                    CompanyProduct.product_authorisation,
                    CompanyProduct.marketing_status,
                    CompanyProduct.approval_type_id,
                    CompanyProduct.slug,
                    CompanyProduct.synonym,
                    CompanyProduct.is_active,
                    CompanyProduct.client_id,
                ),
                # lookups
                selectinload(CompanyProduct.type_of_product_rel),
                selectinload(CompanyProduct.country_of_authorisation),
                selectinload(CompanyProduct.form_of_admin),
                selectinload(CompanyProduct.route_of_administration),
                selectinload(CompanyProduct.approval_type),
                # M2M + nested lookup
                selectinload(CompanyProduct.active_substances).options(
                    load_only(
                        ActiveSubstance.id,
                        ActiveSubstance.ingredient_name,
                        ActiveSubstance.slug,
                    )
                ),
            )
            .where(CompanyProduct.id == company_product_id)
        )

        company_product = await self.session.scalar(stmt)

        if not company_product:
            raise CompanyProductNotFoundError()

        # Build active substances response
        active_substances = [
            CompanyProductActiveSubstanceResponse(
                id=a.id, ingredient_name=a.ingredient_name, slug=a.slug
            )
            for a in (company_product.active_substances or [])
        ]

        # If you’ve standardized lookups to objects, keep it consistent:
        return CompanyProductBaseResponse(
            id=company_product.id,
            type_of_product=CompanyProductLookupResponse(
                id=company_product.type_of_product_rel.id,
                name=company_product.type_of_product_rel.name,
            ),
            product_description=company_product.product_description,
            product_id=company_product.product_id,
            authorisation_no=company_product.authorisation_no,
            country_of_authorisation=CompanyProductLookupResponse(
                id=company_product.country_of_authorisation.id,
                name=company_product.country_of_authorisation.name,
            ),
            name_of_holder=company_product.name_of_holder,
            form_of_admin=CompanyProductLookupResponse(
                id=company_product.form_of_admin.id,
                name=company_product.form_of_admin.name,
            ),
            approval_start_date=company_product.approval_start_date,
            route_of_administration=CompanyProductLookupResponse(
                id=company_product.route_of_administration.id,
                name=company_product.route_of_administration.name,
            ),
            product_authorisation=company_product.product_authorisation,
            marketing_status=company_product.marketing_status,
            approval_type=CompanyProductLookupResponse(
                id=company_product.approval_type.id,
                name=company_product.approval_type.name,
            ),
            slug=company_product.slug,
            is_active=company_product.is_active,
            synonym=company_product.synonym,
            active_substances=active_substances,
        )

    async def get_company_products(
        self,
        params: PaginationParams,
        client_id: Optional[str] = None,
        is_active: Optional[bool] = None,
        type_of_products: Optional[list[str]] = None,
        product_description: Optional[str] = None,
        authorisation_no: Optional[str] = None,
        country_of_authorisation_ids: Optional[list[str]] = None,
        form_of_admin_ids: Optional[list[str]] = None,
        active_substance_ids: Optional[list[str]] = None,
        order_by: Optional[CompanyProductSortBy] = None,
    ) -> Page[CompanyProductBaseResponse]:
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
            order_by: Order by field
            active_substance_ids: Filter by active substance
        Returns:
            Paginated list of CompanyProduct objects
        """
        query = (
            select(CompanyProduct)
            .where(CompanyProduct.client_id == client_id)
            .options(
                # load only what you need from base table to reduce payload
                load_only(
                    CompanyProduct.id,
                    CompanyProduct.type_of_product,
                    CompanyProduct.product_description,
                    CompanyProduct.product_id,
                    CompanyProduct.authorisation_no,
                    CompanyProduct.country_of_authorisation_id,
                    CompanyProduct.name_of_holder,
                    CompanyProduct.form_of_admin_id,
                    CompanyProduct.approval_start_date,
                    CompanyProduct.route_of_administration_id,
                    CompanyProduct.product_authorisation,
                    CompanyProduct.marketing_status,
                    CompanyProduct.approval_type_id,
                    CompanyProduct.slug,
                    CompanyProduct.is_active,
                    CompanyProduct.synonym,
                ),
                # lookups
                selectinload(CompanyProduct.type_of_product_rel),
                selectinload(CompanyProduct.country_of_authorisation),
                selectinload(CompanyProduct.form_of_admin),
                selectinload(CompanyProduct.route_of_administration),
                selectinload(CompanyProduct.approval_type),
                # M2M + nested lookup
                selectinload(CompanyProduct.active_substances).options(
                    load_only(
                        ActiveSubstance.id,
                        ActiveSubstance.ingredient_name,
                        ActiveSubstance.slug,
                    )
                ),
            )
        )

        # Filters
        conditions = []
        if is_active is not None:
            conditions.append(CompanyProduct.is_active == is_active)
        if type_of_products:
            # expecting lookup id
            conditions.append(CompanyProduct.type_of_product.in_(type_of_products))
        if product_description:
            conditions.append(
                CompanyProduct.product_description.ilike(f"%{product_description}%")
            )
        if authorisation_no:
            conditions.append(
                CompanyProduct.authorisation_no.ilike(f"%{authorisation_no}%")
            )
        if country_of_authorisation_ids:
            conditions.append(
                CompanyProduct.country_of_authorisation_id.in_(
                    country_of_authorisation_ids
                )
            )
        if form_of_admin_ids:
            conditions.append(CompanyProduct.form_of_admin_id.in_(form_of_admin_ids))
        if active_substance_ids:
            conditions.append(
                CompanyProduct.active_substances.any(
                    ActiveSubstance.id.in_(active_substance_ids)
                )
            )
        if conditions:
            query = query.where(and_(*conditions))

        sort_options = {
            CompanyProductSortBy.PRODUCT_ID_ASC: CompanyProduct.product_id.asc(),
            CompanyProductSortBy.PRODUCT_ID_DESC: CompanyProduct.product_id.desc(),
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
        sort_order = sort_options.get(order_by, CompanyProduct.updated_at.desc())
        query = query.order_by(sort_order)

        page = await paginate(self.session, query, params)

        # Map ORM → response
        items: list[CompanyProductBaseResponse] = []
        for cp in page.items:
            active_substances = [
                CompanyProductActiveSubstanceResponse(
                    id=asub.id, ingredient_name=asub.ingredient_name, slug=asub.slug
                )
                for asub in (cp.active_substances or [])
            ]

            items.append(
                CompanyProductBaseResponse(
                    id=cp.id,
                    # since type_of_product is FK, use related object's name
                    type_of_product=CompanyProductLookupResponse(
                        id=cp.type_of_product_rel.id, name=cp.type_of_product_rel.name
                    ),
                    product_description=cp.product_description,
                    product_id=cp.product_id,
                    authorisation_no=cp.authorisation_no,
                    country_of_authorisation=CompanyProductLookupResponse(
                        id=cp.country_of_authorisation.id,
                        name=cp.country_of_authorisation.name,
                    ),
                    name_of_holder=cp.name_of_holder,
                    form_of_admin=CompanyProductLookupResponse(
                        id=cp.form_of_admin.id, name=cp.form_of_admin.name
                    ),
                    approval_start_date=cp.approval_start_date,
                    route_of_administration=CompanyProductLookupResponse(
                        id=cp.route_of_administration.id,
                        name=cp.route_of_administration.name,
                    ),
                    product_authorisation=cp.product_authorisation,
                    marketing_status=cp.marketing_status,
                    approval_type=CompanyProductLookupResponse(
                        id=cp.approval_type.id, name=cp.approval_type.name
                    ),
                    slug=cp.slug,
                    is_active=cp.is_active,
                    synonym=cp.synonym,
                    active_substances=active_substances,
                )
            )

        page.items = items
        return page

    async def update_company_product(
        self,
        company_product_id: str,
        client_id: Optional[str] = None,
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
        synonym: Optional[str] = None,
        active_substance_ids: Optional[list[str]] = None,
        user_id: str = None,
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
            synonym: New synonym (optional)
            active_substance_ids: New list of active substance IDs (optional)
            user_id: ID of the user updating the company product

        Returns:
            The updated CompanyProduct object

        Raises:
            CompanyProductNotFoundError: If the company product is not found
            Various validation errors if validation fails
        """
        stmt = (
            select(CompanyProduct)
            .options(
                load_only(
                    CompanyProduct.id,
                    CompanyProduct.type_of_product,
                    CompanyProduct.product_description,
                    CompanyProduct.authorisation_no,
                    CompanyProduct.country_of_authorisation_id,
                    CompanyProduct.name_of_holder,
                    CompanyProduct.form_of_admin_id,
                    CompanyProduct.approval_start_date,
                    CompanyProduct.route_of_administration_id,
                    CompanyProduct.product_authorisation,
                    CompanyProduct.marketing_status,
                    CompanyProduct.approval_type_id,
                    CompanyProduct.slug,
                    CompanyProduct.is_active,
                    CompanyProduct.synonym,
                    CompanyProduct.product_id,
                    CompanyProduct.client_id,
                ),
                # lookups
                selectinload(CompanyProduct.type_of_product_rel),
                selectinload(CompanyProduct.country_of_authorisation),
                selectinload(CompanyProduct.form_of_admin),
                selectinload(CompanyProduct.route_of_administration),
                selectinload(CompanyProduct.approval_type),
                # M2M + nested lookup
                selectinload(CompanyProduct.active_substances).options(
                    load_only(
                        ActiveSubstance.id,
                        ActiveSubstance.ingredient_name,
                        ActiveSubstance.term_id,
                        ActiveSubstance.strength_value,
                        ActiveSubstance.slug,
                        ActiveSubstance.strength_unit_id,
                    ),
                    selectinload(ActiveSubstance.strength_unit),
                ),
            )
            .where(CompanyProduct.id == company_product_id)
        )

        company_product = await self.session.scalar(stmt)

        if not company_product:
            raise CompanyProductNotFoundError()

        # Validate lookup values if being updated
        if type_of_product:
            await self._validate_lookup_value(type_of_product, "type_of_product")
        if country_of_authorisation_id:
            await self._validate_lookup_value(
                country_of_authorisation_id, "country_of_authorisation"
            )
        if form_of_admin_id:
            await self._validate_lookup_value(form_of_admin_id, "form_of_admin")
        if route_of_administration_id:
            await self._validate_lookup_value(
                route_of_administration_id, "route_of_administration"
            )
        if approval_type_id:
            await self._validate_lookup_value(approval_type_id, "approval_type")

        # Validate active substances if being updated
        if active_substance_ids is not None:
            await self._validate_active_substances(active_substance_ids)

        # Update fields
        if type_of_product is not None:
            company_product.type_of_product = type_of_product
        if product_description is not None:
            company_product.product_description = product_description
            company_product.slug = await self._generate_slug(
                company_product.product_description, company_product.product_id
            )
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
                raise InvalidDateFormatError()
        if route_of_administration_id is not None:
            company_product.route_of_administration_id = route_of_administration_id
        if product_authorisation is not None:
            company_product.product_authorisation = product_authorisation
        if marketing_status is not None:
            company_product.marketing_status = marketing_status
        if approval_type_id is not None:
            company_product.approval_type_id = approval_type_id
        if synonym is not None:
            company_product.synonym = synonym

        company_product.updated_by = user_id

        # Update active substance links if provided
        if active_substance_ids is not None:
            await self._manage_active_substance_links(
                company_product.id, active_substance_ids, user_id, is_update=True
            )

        await self.session.flush()
        await self.session.refresh(company_product)

        return company_product

    async def update_company_product_status(
        self,
        company_product_id: str,
        client_id: Optional[str] = None,
        user_id: str = None,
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
        stmt = (
            select(CompanyProduct)
            .options(
                load_only(
                    CompanyProduct.id,
                    CompanyProduct.is_active,
                    CompanyProduct.updated_by,
                )
            )
            .where(CompanyProduct.id == company_product_id)
        )

        company_product = await self.session.scalar(stmt)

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
            message=CompanyProductMessage.COMPANY_PRODUCT_STATUS_UPDATED,
        )
