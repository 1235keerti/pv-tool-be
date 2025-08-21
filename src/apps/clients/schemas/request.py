from typing import Optional

from pydantic import Field, model_validator

from apps.media.schemas.request import MediaRequest
from core.common_helpers import validate_string_fields
from core.utils import CamelCaseModel


class CreateClientRequest(CamelCaseModel):
    """Schema for creating a new client."""

    name: str = Field(
        ..., min_length=1, max_length=128, description="Name of the client"
    )
    code: str = Field(
        ..., min_length=1, max_length=16, description="Unique code for the client"
    )
    media: MediaRequest = Field(..., description="Media file information")
    is_active: bool = Field(True, description="Whether the client is active")

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    # The code validation can be included in the model validator instead of a separate field validator.
    @model_validator(mode="before")
    def validate_code_and_trim(cls, values):
        """Trim whitespace from 'name' and 'code' fields if present"""
        if isinstance(values, dict):
            if "name" in values and isinstance(values["name"], str):
                values["name"] = values["name"].strip()
            if "code" in values and isinstance(values["code"], str):
                code = values["code"].strip()
                # Validate that code contains only alphanumeric characters, hyphens, and underscores
                if not code.replace("-", "").replace("_", "").isalnum():
                    raise ValueError(
                        "Code must contain only alphanumeric characters, hyphens, and underscores"
                    )
                values["code"] = code.upper()
        return values


class UpdateClientRequest(CamelCaseModel):
    """Schema for updating an existing client."""

    name: str = Field(
        ..., min_length=1, max_length=128, description="Name of the client"
    )
    code: str = Field(
        ..., min_length=1, max_length=16, description="Unique code for the client"
    )
    description: Optional[str] = Field(
        None, max_length=255, description="Description of the client"
    )
    meta_data: Optional[dict] = Field(
        None, description="Additional metadata for the client"
    )
    media: MediaRequest = Field(..., description="Media file information")
    is_active: Optional[bool] = Field(None, description="Whether the client is active")
    reason: str = Field(
        ..., min_length=1, max_length=255, description="Reason for updating the client"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @model_validator(mode="before")
    def strip_and_validate_fields(cls, values):
        """Strip whitespace from 'name', 'code', 'description', and 'reason' if present"""
        # Strip whitespace from 'name', 'code', 'description', and 'reason' if present
        if isinstance(values, dict):
            for field in ["name", "code", "description", "reason"]:
                if field in values and isinstance(values[field], str):
                    values[field] = values[field].strip()
            # Validate code
            code = values.get("code")
            if code is not None:
                if not code.replace("-", "").replace("_", "").isalnum():
                    raise ValueError(
                        "Code must contain only alphanumeric characters, hyphens, and underscores"
                    )
                values["code"] = code.upper()
        return values


class ListClientsRequest(CamelCaseModel):
    """Schema for listing clients with filters and pagination."""

    page: int = Field(1, ge=1, description="Page number")
    size: int = Field(10, ge=1, le=100, description="Number of items per page")
    search: Optional[str] = Field(
        None, description="Search term for name, code, or description"
    )
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    sort_by: Optional[str] = Field(None, description="Field to sort by")
    sort_order: str = Field("desc", description="Sort order (asc or desc)")
