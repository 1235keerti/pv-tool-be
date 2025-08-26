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

    message: str = "Invalid country of authorisation"


class InvalidFormOfAdminError(BadRequestError):
    """Exception raised when form of admin is invalid."""

    message: str = "Invalid form of admin"


class InvalidRouteOfAdministrationError(BadRequestError):
    """Exception raised when route of administration is invalid."""

    message: str = "Invalid route of administration"


class InvalidApprovalTypeError(BadRequestError):
    """Exception raised when approval type is invalid."""

    message: str = "Invalid approval type"


class InvalidTypeOfProductError(BadRequestError):
    """Exception raised when type of product is invalid."""

    message: str = "Invalid type of product"


class DuplicateAuthorisationNumberError(AlreadyExistsError):
    """Exception raised when authorisation number already exists."""

    message: str = "Company product with this authorisation number already exists"


class InvalidSlugError(BadRequestError):
    """Exception raised when slug format is invalid."""

    message: str = "Invalid slug format"


class SlugAlreadyExistsError(AlreadyExistsError):
    """Exception raised when slug already exists."""

    message: str = "Slug already exists"


class InvalidProductDescriptionError(BadRequestError):
    """Exception raised when product description is invalid."""

    message: str = "Invalid product description"


class InvalidAuthorisationNumberError(BadRequestError):
    """Exception raised when authorisation number is invalid."""

    message: str = "Invalid authorisation number"


class InvalidNameOfHolderError(BadRequestError):
    """Exception raised when name of holder is invalid."""

    message: str = "Invalid name of holder"


class InvalidApprovalStartDateError(BadRequestError):
    """Exception raised when approval start date is invalid."""

    message: str = "Invalid approval start date"


class ReasonRequiredError(BadRequestError):
    """Exception raised when reason is required but not provided."""

    message: str = "Reason is required for this operation"


class NoFieldsToUpdateError(BadRequestError):
    """Exception raised when no fields are provided for update."""

    message: str = "At least one field must be provided for update"


class ActiveSubstanceNotFoundError(BadRequestError):
    """Exception raised when active substance is not found."""

    message: str = "One or more active substances not found"


class ActiveSubstanceNotActiveError(BadRequestError):
    """Exception raised when active substance is not active."""

    message: str = "One or more active substances are not active"
