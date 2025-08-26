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


class UpdateActiveSubstanceRequest(BaseModel):
    """Request model for updating an active substance."""

    ingredient_name: Optional[str] = Field(
        None, min_length=1, max_length=255, description="The active substance's ingredient name"
    )
    term_id: Optional[str] = Field(
        None, min_length=1, max_length=255, description="The active substance's term ID"
    )
    term_version_date_number: Optional[str] = Field(
        None, min_length=1, max_length=255, description="The active substance's term version date number"
    )
    strength_value: Optional[str] = Field(
        None, min_length=1, max_length=255, description="The active substance's strength value"
    )
    strength_unit_id: Optional[str] = Field(
        None, min_length=1, max_length=255, description="The active substance's strength unit ID"
    )
    reason: str = Field(
        ..., min_length=1, max_length=500, description="Reason for updating the active substance"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("ingredient_name", "term_id", "term_version_date_number", "strength_value", "strength_unit_id", "reason", mode="before")
    @classmethod
    def strip_string_fields(cls, v: str) -> str:
        """Strip whitespace from string fields."""
        return v.strip() if v else v

    @model_validator(mode="after")
    def check_at_least_one_field(self) -> "UpdateActiveSubstanceRequest":
        """Check that at least one field is provided for update."""
        if not any([
            self.ingredient_name is not None,
            self.term_id is not None,
            self.term_version_date_number is not None,
            self.strength_value is not None,
            self.strength_unit_id is not None
        ]):
            raise ValueError("At least one field must be provided for update")
        return self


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
    active_substance_ids: list[str] = Field(
        ..., min_items=1, description="List of active substance IDs to associate with the company product"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("product_description", "authorisation_no", "name_of_holder", "approval_start_date", mode="before")
    @classmethod
    def strip_string_fields(cls, v: str) -> str:
        """Strip whitespace from string fields."""
        return v.strip() if v else v


class UpdateCompanyProductRequest(BaseModel):
    """Request model for updating a company product."""

    type_of_product: Optional[str] = Field(
        None, description="The company product's type of product"
    )
    product_description: Optional[str] = Field(
        None, min_length=1, max_length=500, description="The company product's product description"
    )
    authorisation_no: Optional[str] = Field(
        None, min_length=1, max_length=255, description="The company product's authorisation number"
    )
    country_of_authorisation_id: Optional[str] = Field(
        None, min_length=1, max_length=64, description="The company product's country of authorisation ID"
    )
    name_of_holder: Optional[str] = Field(
        None, min_length=1, max_length=500, description="The company product's name of holder"
    )
    form_of_admin_id: Optional[str] = Field(
        None, min_length=1, max_length=64, description="The company product's form of admin ID"
    )
    approval_start_date: Optional[str] = Field(
        None, description="The company product's approval start date (YYYY-MM-DD format)"
    )
    route_of_administration_id: Optional[str] = Field(
        None, min_length=1, max_length=64, description="The company product's route of administration ID"
    )
    product_authorisation: Optional[bool] = Field(
        None, description="The company product's product authorisation status"
    )
    marketing_status: Optional[bool] = Field(
        None, description="The company product's marketing status"
    )
    approval_type_id: Optional[str] = Field(
        None, min_length=1, max_length=64, description="The company product's approval type ID"
    )
    active_substance_ids: Optional[list[str]] = Field(
        None, min_items=1, description="List of active substance IDs to associate with the company product"
    )
    reason: str = Field(
        ..., min_length=1, max_length=500, description="Reason for updating the company product"
    )

    _validate_string_fields = model_validator(mode="before")(validate_string_fields)

    @field_validator("product_description", "authorisation_no", "name_of_holder", "approval_start_date", "reason", mode="before")
    @classmethod
    def strip_string_fields(cls, v: str) -> str:
        """Strip whitespace from string fields."""
        return v.strip() if v else v

    @model_validator(mode="after")
    def check_at_least_one_field(self) -> "UpdateCompanyProductRequest":
        """Check that at least one field is provided for update."""
        if not any([
            self.type_of_product is not None,
            self.product_description is not None,
            self.authorisation_no is not None,
            self.country_of_authorisation_id is not None,
            self.name_of_holder is not None,
            self.form_of_admin_id is not None,
            self.approval_start_date is not None,
            self.route_of_administration_id is not None,
            self.product_authorisation is not None,
            self.marketing_status is not None,
            self.approval_type_id is not None,
            self.active_substance_ids is not None
        ]):
            raise ValueError("At least one field must be provided for update")
        return self


class ExcelCompanyProductRow(BaseModel):
    """Model for Excel company product row data."""
    
    slug: str = Field(..., description="Product slug")
    product_id: str = Field(..., description="Unique product ID")
    type_of_product: str = Field(..., description="Type of product")
    product_description: str = Field(..., description="Product description")
    authorisation_no: str = Field(..., description="Authorisation/Application number")
    country_of_authorisation: str = Field(..., description="Country of authorisation/application")
    name_of_holder: str = Field(..., description="Name of holder/applicant")
    form_of_admin: str = Field(..., description="Form of administration")
    approval_start_date: str = Field(..., description="Approval start date")
    route_of_administration: str = Field(..., description="Route of administration")
    product_authorisation: str = Field(..., description="Product authorization")
    marketing_status: str = Field(..., description="Marketing status")
    approval_type: str = Field(..., description="Approval type")
    status: str = Field(..., description="Status")
    synonym: Optional[str] = Field(None, description="Product synonym")
    client_id: Optional[str] = Field(None, description="Client ID")


class ExcelActiveSubstanceRow(BaseModel):
    """Model for Excel active substance row data."""
    
    company_product_slug: str = Field(..., description="Company product slug")
    active_ingredient: str = Field(..., description="Active ingredient name")
    term_id_version_date_number: str = Field(..., description="Term ID version date/number")
    term_id: str = Field(..., description="Term ID")
    strength_number: str = Field(..., description="Strength (number)")
    strength_unit: str = Field(..., description="Strength (unit)")


class ExcelImportRequest(BaseModel):
    """Request model for Excel import."""
    
    company_products: list[ExcelCompanyProductRow] = Field(..., description="Company products data")
    active_substances: list[ExcelActiveSubstanceRow] = Field(..., description="Active substances data")
