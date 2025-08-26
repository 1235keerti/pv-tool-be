from datetime import datetime

from pydantic import Field

from core.utils import CamelCaseModel


class ActiveSubstanceUnitResponse(CamelCaseModel):
    """Response model for active substance with strength unit details."""

    id: str = Field(..., description="The active substance's strength unit ID")
    name: str = Field(..., description="The strength unit's name")


class ActiveSubstanceBaseResponse(CamelCaseModel):
    """Base response model for active substance."""

    id: str = Field(..., description="The active substance's unique identifier")
    ingredient_name: str = Field(
        ..., description="The active substance's ingredient name"
    )
    term_id: str = Field(..., description="The active substance's term ID")
    term_version_date_number: str = Field(
        ..., description="The active substance's term version date number"
    )
    strength_value: str = Field(
        ..., description="The active substance's strength value"
    )
    strength_unit: ActiveSubstanceUnitResponse = Field(
        ..., description="The active substance's strength unit"
    )
    slug: str = Field(..., description="The active substance's unique slug")
    is_active: bool = Field(..., description="The active substance's active status")


class ActiveSubstanceStatusResponse(CamelCaseModel):
    """Response model for active substance status information."""

    id: str
    is_active: bool
    message: str


class CompanyProductLookupResponse(CamelCaseModel):
    """Response model for company product lookup values."""

    id: str = Field(..., description="The lookup value's ID")
    name: str = Field(..., description="The lookup value's name")


class CompanyProductActiveSubstanceResponse(CamelCaseModel):
    """Response model for company product active substance details."""

    id: str = Field(..., description="The active substance's ID")
    ingredient_name: str = Field(
        ..., description="The active substance's ingredient name"
    )
    term_id: str = Field(..., description="The active substance's term ID")
    strength_value: str = Field(
        ..., description="The active substance's strength value"
    )
    strength_unit: CompanyProductLookupResponse = Field(
        ..., description="The active substance's strength unit"
    )
    slug: str = Field(..., description="The active substance's slug")


class CompanyProductBaseResponse(CamelCaseModel):
    """Base response model for company product."""

    id: str = Field(..., description="The company product's unique identifier")
    type_of_product: CompanyProductLookupResponse = Field(
        ..., description="The company product's type of product"
    )
    product_description: str = Field(
        ..., description="The company product's product description"
    )
    authorisation_no: str = Field(
        ..., description="The company product's authorisation number"
    )
    country_of_authorisation: CompanyProductLookupResponse = Field(
        ..., description="The company product's country of authorisation"
    )
    name_of_holder: str = Field(..., description="The company product's name of holder")
    form_of_admin: CompanyProductLookupResponse = Field(
        ..., description="The company product's form of admin"
    )
    approval_start_date: datetime = Field(
        ..., description="The company product's approval start date"
    )
    route_of_administration: CompanyProductLookupResponse = Field(
        ..., description="The company product's route of administration"
    )
    product_authorisation: bool = Field(
        ..., description="The company product's product authorisation status"
    )
    marketing_status: bool = Field(
        ..., description="The company product's marketing status"
    )
    approval_type: CompanyProductLookupResponse = Field(
        ..., description="The company product's approval type"
    )
    slug: str = Field(..., description="The company product's unique slug")
    is_active: bool = Field(..., description="The company product's active status")
    active_substances: list[CompanyProductActiveSubstanceResponse] = Field(
        ..., description="List of associated active substances"
    )


class CompanyProductStatusResponse(CamelCaseModel):
    """Response model for company product status information."""

    id: str
    is_active: bool
    message: str
