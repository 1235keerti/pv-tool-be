from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from core.common_helpers import validate_string_fields


class CreateActiveSubstanceRequest(BaseModel):
    """Request model for creating an active substance."""

    ingredient_name: str = Field(
        ..., min_length=1, max_length=255, description="The active substance's ingredient name"
    )
    term_id: str = Field(
        ..., min_length=1, max_length=255, description="The active substance's term ID"
    )
    term_version_date_number: str = Field(
        ..., min_length=1, max_length=255, description="The active substance's term version date number"
    )
    strength_value: str = Field(
        ..., min_length=1, max_length=255, description="The active substance's strength value"
    )
    strength_unit_id: str = Field(
        ..., min_length=1, max_length=255, description="The active substance's strength unit ID"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("ingredient_name", "term_id", "term_version_date_number", "strength_value", "strength_unit_id", mode="before")
    @classmethod
    def strip_string_fields(cls, v: str) -> str:
        """Strip whitespace from string fields."""
        return v.strip() if v else v


class UpdateActiveSubstanceRequest(CreateActiveSubstanceRequest):
    """Request model for updating an active substance."""

    reason: str = Field(
        ..., min_length=1, max_length=500, description="Reason for updating the active substance"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("ingredient_name", "term_id", "term_version_date_number", "strength_value", "strength_unit_id", "reason", mode="before")
    @classmethod
    def strip_string_fields(cls, v: str) -> str:
        """Strip whitespace from string fields."""
        return v.strip() if v else v


class CreateCompanyProductRequest(BaseModel):
    """Request model for creating a company product."""

    type_of_product: str = Field(
        ..., description="The company product's type of product"
    )
    product_description: str = Field(
        ..., min_length=1, max_length=500, description="The company product's product description"
    )
    authorisation_no: str = Field(
        ..., min_length=1, max_length=255, description="The company product's authorisation number"
    )
    country_of_authorisation_id: str = Field(
        ..., min_length=1, max_length=64, description="The company product's country of authorisation ID"
    )
    name_of_holder: str = Field(
        ..., min_length=1, max_length=500, description="The company product's name of holder"
    )
    form_of_admin_id: str = Field(
        ..., min_length=1, max_length=64, description="The company product's form of admin ID"
    )
    approval_start_date: str = Field(
        ..., description="The company product's approval start date (YYYY-MM-DD format)"
    )
    route_of_administration_id: str = Field(
        ..., min_length=1, max_length=64, description="The company product's route of administration ID"
    )
    product_authorisation: bool = Field(
        ..., description="The company product's product authorisation status"
    )
    marketing_status: bool = Field(
        ..., description="The company product's marketing status"
    )
    approval_type_id: str = Field(
        ..., min_length=1, max_length=64, description="The company product's approval type ID"
    )
    synonym: Optional[str] = Field(
        None, min_length=1, max_length=255, description="The company product's synonym"
    )
    active_substance_ids: list[str] = Field(
        ..., min_items=1, description="List of active substance IDs to associate with the company product"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("product_description", "authorisation_no", "name_of_holder", "approval_start_date", mode="before")
    @classmethod
    def strip_string_fields(cls, v: str) -> str:
        """Strip whitespace from string fields."""
        return v.strip() if v else v


class UpdateCompanyProductRequest(CreateCompanyProductRequest):
    """Request model for updating a company product."""

    reason: str = Field(
        ..., min_length=1, max_length=500, description="Reason for updating the company product"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("product_description", "authorisation_no", "name_of_holder", "approval_start_date", "reason", mode="before")
    @classmethod
    def strip_string_fields(cls, v: str) -> str:
        """Strip whitespace from string fields."""
        return v.strip() if v else v
