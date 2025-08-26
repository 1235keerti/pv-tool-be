"""Services for Company Product."""

from datetime import datetime
from typing import Annotated, Optional

import pandas as pd
from fastapi import Depends, UploadFile
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import paginate
from slugify import slugify
from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from apps.company_product.constants import CompanyProductMessage, CompanyProductSortBy
from apps.company_product.exception import EmptySheetException, InvalidSheetException
from apps.company_product.exceptions.company_product import (
    ActiveSubstanceNotActiveError,
    ActiveSubstanceNotFoundError,
    CompanyProductNotFoundError,
    DuplicateAuthorisationNumberError,
    InvalidApprovalTypeError,
    InvalidCountryOfAuthorisationError,
    InvalidFormOfAdminError,
    InvalidRouteOfAdministrationError,
    InvalidTypeOfProductError,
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
            and_(
                ActiveSubstance.id.in_(active_substance_ids),
                ActiveSubstance.is_active == True,  # noqa: E712
            )
        )
        active_substances = await self.session.scalars(query)
        active_substance_list = active_substances.all()

        if len(active_substance_list) != len(active_substance_ids):
            raise ActiveSubstanceNotFoundError()

        for active_substance in active_substance_list:
            if not active_substance.is_active:
                raise ActiveSubstanceNotActiveError()

    async def _check_duplicate_authorisation_number(
        self, authorisation_no: str, company_product_id: str = None
    ) -> None:
        """
        Check for duplicate authorisation number.

        Args:
            authorisation_no: The authorisation number to check
            company_product_id: The company product ID to exclude from duplicate check (for updates)

        Raises:
            DuplicateAuthorisationNumberError: If authorisation number already exists
        """
        query = select(CompanyProduct).where(
            CompanyProduct.authorisation_no == authorisation_no
        )
        if company_product_id:
            query = query.where(CompanyProduct.id != company_product_id)

        existing_product = await self.session.scalar(query)
        if existing_product:
            raise DuplicateAuthorisationNumberError()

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
            raise ValueError(f"Product ID '{product_id}' already exists")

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
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue

        raise ValueError(
            f"Unable to parse date: {date_str}. Supported formats: DD/MM/YYYY, DD/MM/YY, YYYY-MM-DD"
        )

    async def _generate_unique_slug(
        self, type_of_product: str, product_description: str, authorisation_no: str
    ) -> str:
        """
        Generate a unique slug for the company product.

        Args:
            type_of_product: The type of product
            product_description: The product description
            authorisation_no: The authorisation number

        Returns:
            A unique slug for the company product
        """
        base_slug = slugify(
            f"{type_of_product}-{product_description}-{authorisation_no}"
        )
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

    async def _validate_company_products(self, df: pd.DataFrame) -> list[str]:
        """Validate company products data.

        Args:
            df: Company products dataframe

        Returns:
            List of validation error messages
        """
        errors = []
        product_ids = set()

        for index, row in df.iterrows():
            row_num = index + 2  # Excel row number (1-based + header)

            # Check for duplicate product IDs
            product_id = row["Product Id"]
            if product_id in product_ids:
                errors.append(f"Row {row_num}: Duplicate Product Id '{product_id}'")
            product_ids.add(product_id)

            # Check if Authorisation Number is numeric
            auth_no = row["Authorisation / Application Number"]
            if not pd.isna(auth_no):  # Check if not empty
                try:
                    float(auth_no)  # Try converting to float to check if numeric
                except (ValueError, TypeError):
                    errors.append(
                        f"Row {row_num}: Authorisation Number '{auth_no}' must be numeric"
                    )

            # Check Product Authorization and Marketing status values
            for field in ["Product Authorization", "Marketing status"]:
                value = str(row[field]).strip().lower()
                if value not in ["yes", "no"]:
                    errors.append(
                        f"Row {row_num}: {field} must be 'yes' or 'no', got '{row[field]}'"
                    )

        return errors

    async def _validate_active_substances(self, df: pd.DataFrame) -> list[str]:
        """Validate active substances data.

        Args:
            df: Active substances dataframe

        Returns:
            List of validation error messages
        """
        errors = []

        for index, row in df.iterrows():
            row_num = index + 2  # Excel row number (1-based + header)

            # Check numeric fields
            numeric_fields = [
                "TERM ID VERSION DATE/NUMBER",
                "TERM ID",
                "STRENGTH (Number)",
            ]

            for field in numeric_fields:
                value = row[field]
                if not pd.isna(value):  # Check if not empty
                    try:
                        float(value)  # Try converting to float to check if numeric
                    except (ValueError, TypeError):
                        errors.append(
                            f"Row {row_num}: {field} must be numeric, got '{value}'"
                        )

        return errors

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

            if active_substances_df.empty:
                raise ValueError("Active Substances sheet is empty")

            # Validate required columns
            required_company_columns = [
                "Slug",
                "Product Id",
                "Type Of Product",
                "Product discription",
                "Authorisation / Application Number",
                "Country of Authorisation / Application",
                "Name of Holder / Applicant",
                "Form of Admin",
                "Approval start date",
                "Route of Administration",
                "Product Authorization",
                "Marketing status",
                "Approval type",
                "Status",
            ]

            required_substance_columns = [
                "COMPANY PRODUCT SLUG",
                "ACTIVE INGREDIANT",
                "TERM ID VERSION DATE/NUMBER",
                "TERM ID",
                "STRENGTH (Number)",
                "STRENGTH (Unit)",
            ]

            missing_company_cols = [
                col
                for col in required_company_columns
                if col not in company_products_df.columns
            ]
            missing_substance_cols = [
                col
                for col in required_substance_columns
                if col not in active_substances_df.columns
            ]

            if missing_company_cols:
                raise ValueError(
                    f"Missing columns in Company Products sheet: {', '.join(missing_company_cols)}"
                )

            if missing_substance_cols:
                raise ValueError(
                    f"Missing columns in Active Substances sheet: {', '.join(missing_substance_cols)}"
                )

            # Validate data in both sheets
            company_validation_errors = await self._validate_company_products(
                company_products_df
            )
            substance_validation_errors = await self._validate_active_substances(
                active_substances_df
            )

            # If there are any validation errors, raise them
            if company_validation_errors or substance_validation_errors:
                error_message = "Validation errors found:\n"
                if company_validation_errors:
                    error_message += "\nCompany Products:\n" + "\n".join(
                        company_validation_errors
                    )
                if substance_validation_errors:
                    error_message += "\nActive Substances:\n" + "\n".join(
                        substance_validation_errors
                    )
                raise ValueError(error_message)

            # Store mappings for linking
            product_slug_to_id = {}
            substance_mappings = {}

            # Process company products
            company_products_created = 0
            company_products_updated = 0
            company_products_errors = []

            for index, row in company_products_df.iterrows():
                try:
                    # Convert authorisation number to string
                    auth_no = str(row["Authorisation / Application Number"])

                    # Find lookup values
                    country_id = await self._find_lookup_value_by_name(
                        row["Country of Authorisation / Application"]
                    )
                    form_admin_id = await self._find_lookup_value_by_name(
                        row["Form of Admin"]
                    )
                    route_admin_id = await self._find_lookup_value_by_name(
                        row["Route of Administration"]
                    )
                    approval_type_id = await self._find_lookup_value_by_name(
                        row["Approval type"]
                    )
                    type_of_product_id = await self._find_lookup_value_by_name(
                        row["Type Of Product"]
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
                        raise ValueError(f"Lookup values not found for row {index + 2}")

                    # Parse approval date and boolean fields
                    approval_date = await self._parse_approval_date(
                        row["Approval start date"]
                    )
                    product_auth = await self._parse_boolean_field(
                        row["Product Authorization"]
                    )
                    marketing_status = await self._parse_boolean_field(
                        row["Marketing status"]
                    )
                    is_active = await self._parse_boolean_field(row["Status"])

                    # Prepare values for upsert
                    values = {
                        "type_of_product": type_of_product_id,
                        "product_description": row["Product discription"],
                        "authorisation_no": auth_no,
                        "country_of_authorisation_id": country_id,
                        "name_of_holder": row["Name of Holder / Applicant"],
                        "form_of_admin_id": form_admin_id,
                        "approval_start_date": approval_date,
                        "route_of_administration_id": route_admin_id,
                        "product_authorisation": product_auth,
                        "marketing_status": marketing_status,
                        "approval_type_id": approval_type_id,
                        "is_active": is_active,
                        "slug": row["Slug"],
                        "product_id": row["Product Id"],
                        "synonym": row.get("Synonym"),
                        "client_id": client_id,
                        "updated_by": user_id,
                        "updated_at": datetime.now(),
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
                        product_slug_to_id[product.slug] = product.id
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
                        f"Error processing company product row {index + 2}: {str(e)}"
                    )

            # Process active substances
            active_substances_created = 0
            active_substances_updated = 0
            active_substances_errors = []

            for index, row in active_substances_df.iterrows():
                try:
                    # Convert numeric values to strings
                    strength_value = str(row["STRENGTH (Number)"])
                    term_id = str(row["TERM ID"])
                    term_version_date_number = str(row["TERM ID VERSION DATE/NUMBER"])
                    product_slug = row[
                        "COMPANY PRODUCT SLUG"
                    ]  # Get product slug from Excel

                    # Find strength unit lookup value
                    strength_unit_id = await self._find_lookup_value_by_name(
                        row["STRENGTH (Unit)"]
                    )

                    if not strength_unit_id:
                        raise ValueError(
                            f"Strength unit lookup value not found for row {index + 2}"
                        )

                    # Prepare values for upsert
                    values = {
                        "ingredient_name": row["ACTIVE INGREDIANT"],
                        "term_id": term_id,
                        "term_version_date_number": term_version_date_number,
                        "strength_value": strength_value,
                        "strength_unit_id": strength_unit_id,
                        "slug": slugify(
                            f"{row['ACTIVE INGREDIANT']}-{term_id}-{strength_value}-{row['STRENGTH (Unit)']}"
                        ),
                        "updated_by": user_id,
                        "updated_at": datetime.now(),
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
                        await self._create_active_substance_links(
                            company_product_id=product_slug_to_id[product_slug],
                            active_substance_ids=substance_ids,
                            user_id=user_id,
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
            raise ValueError(f"Excel import failed: {str(e)}")

    async def _create_active_substance_links(
        self, company_product_id: str, active_substance_ids: list[str], user_id: str
    ) -> None:
        """
        Create or update links between company product and active substances.
        Preserves existing links and updates timestamps for existing combinations.

        Args:
            company_product_id: The company product ID
            active_substance_ids: List of active substance IDs
            user_id: ID of the user creating/updating the links
        """
        # Get existing links for this product
        existing_links_query = select(CompanyProductActiveSubstanceLink).where(
            CompanyProductActiveSubstanceLink.company_product_id == company_product_id
        )
        result = await self.session.execute(existing_links_query)
        existing_links = result.scalars().all()

        # Create a set of existing combinations for quick lookup
        existing_combinations = {
            (link.company_product_id, link.active_substance_id)
            for link in existing_links
        }

        # Update timestamps for existing combinations and create new links
        for active_substance_id in active_substance_ids:
            if (company_product_id, active_substance_id) in existing_combinations:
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
            else:
                # Create new link only if combination doesn't exist
                link = CompanyProductActiveSubstanceLink(
                    company_product_id=company_product_id,
                    active_substance_id=active_substance_id,
                    created_by=user_id,
                    updated_by=user_id,
                )
                self.session.add(link)

    async def _update_active_substance_links(
        self, company_product_id: str, active_substance_ids: list[str], user_id: str
    ) -> None:
        """
        Update links between company product and active substances.

        Args:
            company_product_id: The company product ID
            active_substance_ids: List of active substance IDs
            user_id: ID of the user updating the links
        """

        # Create new links
        await self._create_active_substance_links(
            company_product_id, active_substance_ids, user_id
        )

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
        user_id: str = None,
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

        # Check for duplicate authorisation number
        await self._check_duplicate_authorisation_number(authorisation_no)

        # Check for duplicate product ID if provided
        if product_id:
            await self._check_duplicate_product_id(product_id)

        # Generate slug if not provided
        if not slug:
            slug = await self._generate_unique_slug(
                type_of_product, product_description, authorisation_no
            )

        # Parse approval start date
        try:
            parsed_date = datetime.strptime(approval_start_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Invalid date format. Use YYYY-MM-DD")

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
            product_id=product_id
            or f"P-{client_id}-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            synonym=synonym,
            client_id=client_id,
            created_by=user_id,
            updated_by=user_id,
        )

        self.session.add(company_product)
        await self.session.flush()
        await self.session.refresh(company_product)

        # Create active substance links
        await self._create_active_substance_links(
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

        if client_id:
            stmt = stmt.where(CompanyProduct.client_id == client_id)

        company_product = await self.session.scalar(stmt)

        if not company_product:
            raise CompanyProductNotFoundError()

        # Build active substances response
        active_substances = [
            CompanyProductActiveSubstanceResponse(
                id=a.id,
                ingredient_name=a.ingredient_name,
                term_id=a.term_id,
                strength_value=a.strength_value,
                strength_unit=CompanyProductLookupResponse(
                    id=a.strength_unit.id, name=a.strength_unit.name
                ),
                slug=a.slug,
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
            active_substances=active_substances,
        )

    async def get_company_products(
        self,
        params: PaginationParams,
        client_id: Optional[str] = None,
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
            # load only what you need from base table to reduce payload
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
                # selectinload(ActiveSubstance.strength_unit).load_only("id", "name"),
            ),
        )

        # Filters
        conditions = []
        if client_id:
            conditions.append(CompanyProduct.client_id == client_id)
        if is_active is not None:
            conditions.append(CompanyProduct.is_active == is_active)
        if type_of_product:
            # expecting lookup id
            conditions.append(CompanyProduct.type_of_product == type_of_product)
        if product_description:
            conditions.append(
                CompanyProduct.product_description.ilike(f"%{product_description}%")
            )
        if authorisation_no:
            conditions.append(
                CompanyProduct.authorisation_no.ilike(f"%{authorisation_no}%")
            )
        if country_of_authorisation_id:
            conditions.append(
                CompanyProduct.country_of_authorisation_id
                == country_of_authorisation_id
            )
        if form_of_admin_id:
            conditions.append(CompanyProduct.form_of_admin_id == form_of_admin_id)
        if route_of_administration_id:
            conditions.append(
                CompanyProduct.route_of_administration_id == route_of_administration_id
            )
        if approval_type_id:
            conditions.append(CompanyProduct.approval_type_id == approval_type_id)

        if conditions:
            query = query.where(and_(*conditions))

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

        # Map ORM → response
        items: list[CompanyProductBaseResponse] = []
        for cp in page.items:
            active_substances = [
                CompanyProductActiveSubstanceResponse(
                    id=asub.id,
                    ingredient_name=asub.ingredient_name,
                    term_id=asub.term_id,
                    strength_value=asub.strength_value,
                    strength_unit=CompanyProductLookupResponse(
                        id=asub.strength_unit.id, name=asub.strength_unit.name
                    ),
                    slug=asub.slug,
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

        if client_id:
            stmt = stmt.where(CompanyProduct.client_id == client_id)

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

        # Check for duplicate authorisation number if being updated
        if authorisation_no:
            await self._check_duplicate_authorisation_number(
                authorisation_no, company_product_id
            )

        # Update fields
        if type_of_product is not None:
            company_product.type_of_product = type_of_product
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
                company_product.type_of_product,
                company_product.product_description,
                company_product.authorisation_no,
            )

        company_product.updated_by = user_id

        # Update active substance links if provided
        if active_substance_ids is not None:
            await self._update_active_substance_links(
                company_product.id, active_substance_ids, user_id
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
                    CompanyProduct.client_id,
                    CompanyProduct.updated_at,
                )
            )
            .where(CompanyProduct.id == company_product_id)
        )

        if client_id:
            stmt = stmt.where(CompanyProduct.client_id == client_id)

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
