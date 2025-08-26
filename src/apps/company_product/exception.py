from apps.company_product.constants import CompanyProductMessage
from core.exceptions import BadRequestError


class InvalidSheetException(BadRequestError):
    """Exception raised when the uploaded Excel file does not contain the required sheets."""

    message = CompanyProductMessage.INVALID_SHEET


class EmptySheetException(BadRequestError):
    """Exception raised when the Company Products sheet is empty."""

    message = CompanyProductMessage.COMPANY_PRODUCT_SHEET_EMPTY
