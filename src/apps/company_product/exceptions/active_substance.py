from apps.company_product.constants import ActiveSubstanceErrorMessage
from core.exceptions import (
    AlreadyExistsError,
    BadRequestError,
    NotFoundError,
    UnprocessableEntityError,
)


class ActiveSubstanceNotFoundError(NotFoundError):
    """Exception raised when active substance is not found."""

    message: str = ActiveSubstanceErrorMessage.ACTIVE_SUBSTANCE_NOT_FOUND


class ActiveSubstanceAlreadyExistsError(AlreadyExistsError):
    """Exception raised when active substance already exists."""

    message: str = ActiveSubstanceErrorMessage.ACTIVE_SUBSTANCE_ALREADY_EXISTS


class InvalidStrengthUnitError(BadRequestError):
    """Exception raised when strength unit is invalid."""

    message: str = ActiveSubstanceErrorMessage.INVALID_STRENGTH_UNIT


class ActiveSubstanceValidationError(BadRequestError):
    """Exception raised when active substance validation fails."""

    message: str = ActiveSubstanceErrorMessage.ACTIVE_SUBSTANCE_VALIDATION_FAILED


class DuplicateCombinationError(AlreadyExistsError):
    """Exception raised when duplicate combination is detected."""

    message: str = ActiveSubstanceErrorMessage.DUPLICATE_COMBINATION


class StrengthUnitNotFoundError(BadRequestError):
    """Exception raised when strength unit is not found or inactive."""

    message: str = ActiveSubstanceErrorMessage.STRENGTH_UNIT_NOT_FOUND


class InvalidSlugError(BadRequestError):
    """Exception raised when slug format is invalid."""

    message: str = ActiveSubstanceErrorMessage.INVALID_SLUG


class SlugAlreadyExistsError(AlreadyExistsError):
    """Exception raised when slug already exists."""

    message: str = ActiveSubstanceErrorMessage.SLUG_ALREADY_EXISTS


class InvalidIngredientNameError(BadRequestError):
    """Exception raised when ingredient name is invalid."""

    message: str = ActiveSubstanceErrorMessage.INVALID_INGREDIENT_NAME


class InvalidTermIdError(BadRequestError):
    """Exception raised when term ID is invalid."""

    message: str = ActiveSubstanceErrorMessage.INVALID_TERM_ID


class InvalidStrengthValueError(BadRequestError):
    """Exception raised when strength value is invalid."""

    message: str = ActiveSubstanceErrorMessage.INVALID_STRENGTH_VALUE


class InvalidTermVersionError(BadRequestError):
    """Exception raised when term version is invalid."""

    message: str = ActiveSubstanceErrorMessage.INVALID_TERM_VERSION


class ReasonRequiredError(BadRequestError):
    """Exception raised when reason is required but not provided."""

    message: str = ActiveSubstanceErrorMessage.REASON_REQUIRED


class NoFieldsToUpdateError(BadRequestError):
    """Exception raised when no fields are provided for update."""

    message: str = ActiveSubstanceErrorMessage.NO_FIELDS_TO_UPDATE


class CannotDeleteActiveError(BadRequestError):
    """Exception raised when trying to delete an active substance."""

    message: str = ActiveSubstanceErrorMessage.CANNOT_DELETE_ACTIVE


class CannotActivateDeletedError(BadRequestError):
    """Exception raised when trying to activate a deleted substance."""

    message: str = ActiveSubstanceErrorMessage.CANNOT_ACTIVATE_DELETED
