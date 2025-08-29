from enum import StrEnum


class ActiveSubstanceErrorMessage(StrEnum):
    """Error messages for Active Substance operations."""

    ACTIVE_SUBSTANCE_NOT_FOUND = "Active substance not found"
    ACTIVE_SUBSTANCE_ALREADY_EXISTS = "Active substance already exists"
    INVALID_STRENGTH_UNIT = "Invalid strength unit"
    ACTIVE_SUBSTANCE_VALIDATION_FAILED = "Active substance validation failed"
    DUPLICATE_COMBINATION = "Active substance with this combination already exists"
    STRENGTH_UNIT_NOT_FOUND = "Strength unit not found or inactive"
    INVALID_SLUG = "Invalid slug format"
    SLUG_ALREADY_EXISTS = "Slug already exists"
    INVALID_INGREDIENT_NAME = "Invalid ingredient name"
    INVALID_TERM_ID = "Invalid term ID"
    INVALID_STRENGTH_VALUE = "Invalid strength value"
    INVALID_TERM_VERSION = "Invalid term version date/number"
    REASON_REQUIRED = "Reason is required for this operation"
    NO_FIELDS_TO_UPDATE = "At least one field must be provided for update"
    CANNOT_DELETE_ACTIVE = "Cannot delete active substance"
    CANNOT_ACTIVATE_DELETED = "Cannot activate deleted substance"


class ActiveSubstanceMessage(StrEnum):
    """Success messages for Active Substance operations."""

    ACTIVE_SUBSTANCE_CREATED = "Active substance created successfully"
    ACTIVE_SUBSTANCE_UPDATED = "Active substance updated successfully"
    ACTIVE_SUBSTANCE_STATUS_UPDATED = "Active substance status updated successfully"


class ActiveSubstanceSortBy(StrEnum):
    """Define enum type for sort by options for Active Substance."""

    INGREDIENT_NAME_ASC = "ingredient_name_asc"
    INGREDIENT_NAME_DESC = "ingredient_name_desc"
    TERM_ID_ASC = "term_id_asc"
    TERM_ID_DESC = "term_id_desc"
    STRENGTH_VALUE_ASC = "strength_value_asc"
    STRENGTH_VALUE_DESC = "strength_value_desc"
    CREATED_AT_ASC = "created_at_asc"
    CREATED_AT_DESC = "created_at_desc"
    UPDATED_AT_ASC = "updated_at_asc"
    UPDATED_AT_DESC = "updated_at_desc"
    IS_ACTIVE_ASC = "is_active_asc"
    IS_ACTIVE_DESC = "is_active_desc"


class CompanyProductType(StrEnum):
    """Define enum type for company product type."""

    DEVICE = "DEVICE"
    VACCINE = "VACCINE"
    DRUG = "DRUG"
    COMBINATION = "COMBINATION"


class CompanyProductSortBy(StrEnum):
    """Define enum type for sort by options for Company Product."""

    PRODUCT_ID_ASC = "product_id_asc"
    PRODUCT_ID_DESC = "product_id_desc"
    TYPE_OF_PRODUCT_ASC = "type_of_product_asc"
    TYPE_OF_PRODUCT_DESC = "type_of_product_desc"
    PRODUCT_DESCRIPTION_ASC = "product_description_asc"
    PRODUCT_DESCRIPTION_DESC = "product_description_desc"
    IS_ACTIVE_ASC = "is_active_asc"
    IS_ACTIVE_DESC = "is_active_desc"
    AUTHORISATION_NO_ASC = "authorisation_no_asc"
    AUTHORISATION_NO_DESC = "authorisation_no_desc"
    COUNTRY_OF_AUTHORISATION_ASC = "country_of_authorisation_asc"
    COUNTRY_OF_AUTHORISATION_DESC = "country_of_authorisation_desc"
    FORM_OF_ADMIN_ASC = "form_of_admin_asc"
    FORM_OF_ADMIN_DESC = "form_of_admin_desc"


class CompanyProductMessage(StrEnum):
    """Success messages for Company Product operations."""

    COMPANY_PRODUCT_CREATED = "Company product created successfully"
    COMPANY_PRODUCT_UPDATED = "Company product updated successfully"
    COMPANY_PRODUCT_STATUS_UPDATED = "Company product status updated successfully"
    INVALID_SHEET = "The uploaded Excel file does not contain the required sheets."
    COMPANY_PRODUCT_SHEET_EMPTY = "Company Products sheet is empty"


class CompanyProductErrorMessage(StrEnum):
    """Error messages for Company Product operations."""

    COMPANY_PRODUCT_NOT_FOUND = "Company product not found"
    COMPANY_PRODUCT_ALREADY_EXISTS = "Company product already exists"
    COMPANY_PRODUCT_VALIDATION_FAILED = "Company product validation failed"
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_LINK_FAILED = (
        "Company product active substance link failed"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_NOT_FOUND = (
        "Company product active substance not found"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_ALREADY_EXISTS = (
        "Company product active substance already exists"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_LINK_ALREADY_EXISTS = (
        "Company product active substance link already exists"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_UNLINK_FAILED = (
        "Company product active substance unlink failed"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_ALREADY_UNLINKED = (
        "Company product active substance already unlinked"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_NOT_LINKED = (
        "Company product active substance not linked"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_LINK_NOT_FOUND = (
        "Company product active substance link not found"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_UNLINK_NOT_FOUND = (
        "Company product active substance unlink not found"
    )
    COMPANY_PRODUCT_ACTIVE_SUBSTANCE_LINK_ALREADY_UNLINKED = (
        "Company product active substance link already unlinked"
    )
    INVALID_COUNTRY_OF_AUTHORISATION = "Invalid country of authorisation"
    INVALID_FORM_OF_ADMIN = "Invalid form of admin"
    INVALID_ROUTE_OF_ADMINISTRATION = "Invalid route of administration"
    INVALID_APPROVAL_TYPE = "Invalid approval type"
    INVALID_TYPE_OF_PRODUCT = "Invalid type of product"
    DUPLICATE_AUTHORISATION_NUMBER = "Company product with this authorisation number already exists"
    INVALID_SLUG_FORMAT = "Invalid slug format"
    SLUG_ALREADY_EXISTS = "Slug already exists"
    INVALID_PRODUCT_DESCRIPTION = "Invalid product description"
    INVALID_AUTHORISATION_NUMBER = "Invalid authorisation number"
    INVALID_NAME_OF_HOLDER = "Invalid name of holder"
    INVALID_APPROVAL_START_DATE = "Invalid approval start date"
    REASON_REQUIRED = "Reason is required for this operation"
    NO_FIELDS_TO_UPDATE = "At least one field must be provided for update"
    ACTIVE_SUBSTANCE_NOT_FOUND = "One or more active substances not found"
    ACTIVE_SUBSTANCE_NOT_ACTIVE = "One or more active substances are not active"
    PRODUCT_ID_NOT_FOUND = "Product ID not found"
    INVALID_DATE_FORMAT = "Invalid date format. Please use YYYY-MM-DD"
    MISSING_COLUMNS = "Missing columns in the uploaded Excel file"
    DUPLICATE_PRODUCT_ID = "Duplicate product ID found in the uploaded Excel file"
    INVALID_BOOLEAN_FIELD = "Invalid boolean value"
    INVALID_LOOKUP_VALUE = "Lookup value not found for row"


class CompanyProductColumns(StrEnum):
    """Define enum type for required company columns."""

    SLUG = "Slug"
    PRODUCT_ID = "Product Id"
    TYPE_OF_PRODUCT = "Type Of Product"
    PRODUCT_DESCRIPTION = "Product Description"
    AUTHORISATION_NUMBER = "Authorisation Number"
    COUNTRY_OF_AUTHORISATION = "Country of Authorisation"
    NAME_OF_HOLDER = "Name of Holder"
    FORM_OF_ADMIN = "Form of Admin"
    APPROVAL_START_DATE = "Approval Start Date"
    ROUTE_OF_ADMINISTRATION = "Route of Administration"
    PRODUCT_AUTHORIZATION = "Product Authorization"
    MARKETING_STATUS = "Marketing Status"
    APPROVAL_TYPE = "Approval Type"
    STATUS = "Status"
    SYNONYM = "Synonym"


class ActiveSubstanceColumns(StrEnum):
    """Define enum type for required substance columns."""

    COMPANY_PRODUCT_SLUG = "Company Product Slug"
    ACTIVE_INGREDIENTS = "Active Ingredients"
    TERM_ID_VERSION_DATE_NUMBER = "Term Id Version Date-Number"
    TERM_ID = "Term Id"
    STRENGTH_NUMBER = "Strength-Number"
    STRENGTH_UNIT = "Strength-Unit"
