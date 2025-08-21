from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from apps.roles.constants import MISSING_MODULE_PERMISSIONS
from core.common_helpers import validate_string_fields


class ModulePermissionAssignment(BaseModel):
    """Request model for assigning module permissions to a role."""

    module_id: str
    permission_ids: list[str]


class CreateRoleRequest(BaseModel):
    """Request model for creating a role."""

    name: str = Field(..., min_length=1, max_length=30)
    module_permissions: list[ModulePermissionAssignment]
    description: str | None = Field(None, max_length=100)
    role_metadata: dict[str, Any] | None = None

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("module_permissions")
    @classmethod
    def validate_module_permissions(
        cls, v: list[ModulePermissionAssignment]
    ) -> list[ModulePermissionAssignment]:
        """Validate that at least one module permission is provided."""
        if not v:
            raise ValueError(MISSING_MODULE_PERMISSIONS)
        return v

    @model_validator(mode="before")
    def strip_name_and_description(cls, values):
        """Strip whitespace from name and description fields."""
        if isinstance(values, dict):
            if "name" in values and isinstance(values["name"], str):
                values["name"] = values["name"].strip()
            if "description" in values and isinstance(values["description"], str):
                values["description"] = values["description"].strip()
        return values


class UpdateRoleRequest(CreateRoleRequest):
    """Request model for updating a role."""

    reason: str = Field(
        ..., min_length=1, max_length=500, description="Reason for updating the role"
    )

    @staticmethod
    @field_validator("reason", mode="before")
    def strip_reason(cls, v):
        """Strip whitespace from reason field."""
        if isinstance(v, str):
            return v.strip()
        return v

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)
