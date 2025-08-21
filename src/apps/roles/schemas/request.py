from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from core.common_helpers import validate_string_fields


class ModulePermissionAssignment(BaseModel):
    """Request model for assigning module permissions to a role."""

    module_id: str
    permission_ids: list[str]


class CreateRoleRequest(BaseModel):
    """Request model for creating a role."""

    name: str
    module_permissions: list[ModulePermissionAssignment] | None = None
    description: str | None = None
    role_metadata: dict[str, Any] | None = None

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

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

    reason: str = Field(..., description="Reason for updating the role")

    @staticmethod
    @field_validator("reason", mode="before")
    def strip_reason(cls, v):
        """Strip whitespace from reason field."""
        if isinstance(v, str):
            return v.strip()
        return v

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)
