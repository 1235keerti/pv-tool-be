from apps.company_product.constants import CompanyProductErrorMessage
from core.exceptions import AlreadyExistsError, BadRequestError, NotFoundError


class CompanyProductNotFoundError(NotFoundError):
    """Exception raised when company product is not found."""

    message: str = CompanyProductErrorMessage.COMPANY_PRODUCT_NOT_FOUND


class CompanyProductAlreadyExistsError(AlreadyExistsError):
    """Exception raised when company product already exists."""

    message: str = CompanyProductErrorMessage.COMPANY_PRODUCT_ALREADY_EXISTS


class CompanyProductValidationError(BadRequestError):
    """Exception raised when company product validation fails."""

    message: str = CompanyProductErrorMessage.COMPANY_PRODUCT_VALIDATION_FAILED


class InvalidCountryOfAuthorisationError(BadRequestError):
    """Exception raised when country of authorisation is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_COUNTRY_OF_AUTHORISATION


class InvalidFormOfAdminError(BadRequestError):
    """Exception raised when form of admin is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_FORM_OF_ADMIN


class InvalidRouteOfAdministrationError(BadRequestError):
    """Exception raised when route of administration is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_ROUTE_OF_ADMINISTRATION


class InvalidApprovalTypeError(BadRequestError):
    """Exception raised when approval type is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_APPROVAL_TYPE


class InvalidTypeOfProductError(BadRequestError):
    """Exception raised when type of product is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_TYPE_OF_PRODUCT


class DuplicateAuthorisationNumberError(AlreadyExistsError):
    """Exception raised when authorisation number already exists."""

    message: str = CompanyProductErrorMessage.DUPLICATE_AUTHORISATION_NUMBER


class InvalidSlugError(BadRequestError):
    """Exception raised when slug format is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_SLUG_FORMAT


class SlugAlreadyExistsError(AlreadyExistsError):
    """Exception raised when slug already exists."""

    message: str = CompanyProductErrorMessage.SLUG_ALREADY_EXISTS


class InvalidProductDescriptionError(BadRequestError):
    """Exception raised when product description is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_PRODUCT_DESCRIPTION


class InvalidAuthorisationNumberError(BadRequestError):
    """Exception raised when authorisation number is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_AUTHORISATION_NUMBER


class InvalidNameOfHolderError(BadRequestError):
    """Exception raised when name of holder is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_NAME_OF_HOLDER


class InvalidApprovalStartDateError(BadRequestError):
    """Exception raised when approval start date is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_APPROVAL_START_DATE


class ReasonRequiredError(BadRequestError):
    """Exception raised when reason is required but not provided."""

    message: str = CompanyProductErrorMessage.REASON_REQUIRED


class NoFieldsToUpdateError(BadRequestError):
    """Exception raised when no fields are provided for update."""

    message: str = CompanyProductErrorMessage.NO_FIELDS_TO_UPDATE


class ActiveSubstanceNotFoundError(BadRequestError):
    """Exception raised when active substance is not found."""

    message: str = CompanyProductErrorMessage.ACTIVE_SUBSTANCE_NOT_FOUND


class ActiveSubstanceNotActiveError(BadRequestError):
    """Exception raised when active substance is not active."""

    message: str = CompanyProductErrorMessage.ACTIVE_SUBSTANCE_NOT_ACTIVE

class ProductIdNotFoundError(BadRequestError):
    """Exception raised when product ID is not found."""

    message: str = CompanyProductErrorMessage.PRODUCT_ID_NOT_FOUND

class InvalidDateFormatError(BadRequestError):
    """Exception raised when date format is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_DATE_FORMAT

class MissingColumnsError(BadRequestError):
    """Exception raised when columns are missing."""

    message: str = CompanyProductErrorMessage.MISSING_COLUMNS

class DuplicateProductIdError(AlreadyExistsError):
    """Exception raised when product ID is already exists."""

    message: str = CompanyProductErrorMessage.DUPLICATE_PRODUCT_ID

class InvalidBooleanFieldError(BadRequestError):
    """Exception raised when boolean field is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_BOOLEAN_FIELD

class InvalidLookupValueError(BadRequestError):
    """Exception raised when lookup value is invalid."""

    message: str = CompanyProductErrorMessage.INVALID_LOOKUP_VALUE