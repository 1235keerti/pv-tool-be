from typing import TYPE_CHECKING, List
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Boolean, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.company_product.constants import CompanyProductType
from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin

if TYPE_CHECKING:
    from apps.master_modules.models.setup import LookupValuesModel
    from apps.company_product.models.active_substance import ActiveSubstance


class CompanyProduct(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for representing Company Product information.

    Attributes:
        type_of_product (str): The company product's type of product.
        product_description (str): The company product's product description.
        authorisation_no (str): The company product's authorisation no.
        country_of_authorisation (str): The company product's country of authorisation.
        name_of_holder (str): The company product's name of holder.
        form_of_admin (str): The company product's form of admin.
        approval_start_date (datetime): The company product's approval start date.
        route_of_administration (str): The company product's route of administration.
        product_authorisation (bool): The company product's product authorisation.
        marketing_status (bool): The company product's marketing status.
        approval_type (str): The company product's approval type.
        slug (str): The company product's slug.
        product_id (str): The company product's unique product ID.
        client_id (str): The company product's client ID.
        synonym (str): The company product's synonym.
        is_active (bool): The company product's active status.
    """

    __tablename__ = "company_product"

    type_of_product: Mapped[str] = mapped_column(String(64), nullable=False)
    product_description: Mapped[str] = mapped_column(String(500), nullable=False)
    authorisation_no: Mapped[str] = mapped_column(String(255), nullable=False)
    country_of_authorisation_id: Mapped[str] = mapped_column(ForeignKey("lookup_values_model.id"), nullable=False)
    name_of_holder: Mapped[str] = mapped_column(String(500), nullable=False)
    form_of_admin_id: Mapped[str] = mapped_column(ForeignKey("lookup_values_model.id"), nullable=False)
    approval_start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    route_of_administration_id: Mapped[str] = mapped_column(ForeignKey("lookup_values_model.id"), nullable=False)
    product_authorisation: Mapped[bool] = mapped_column(Boolean, nullable=False)
    marketing_status: Mapped[bool] = mapped_column(Boolean, nullable=False)
    approval_type_id: Mapped[str] = mapped_column(ForeignKey("lookup_values_model.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(500), nullable=False)
    product_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    synonym: Mapped[str] = mapped_column(String(500), nullable=True)

    active_substances: Mapped[List["ActiveSubstance"]] = relationship(
        "ActiveSubstance",
        secondary="company_product_active_substance_link",
        back_populates="company_products"
    )

    __table_args__ = (
        UniqueConstraint("product_id", name="uq_company_product_product_id"),
    )


class CompanyProductActiveSubstanceLink(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for representing CompanyProductActiveSubstanceLink information.

    Attributes:
        company_product_id (str): The company product id.
        active_substance_id (str): The active substance id.
    """

    __tablename__ = "company_product_active_substance_link"

    company_product_id: Mapped[str] = mapped_column(ForeignKey("company_product.id"), nullable=False)
    active_substance_id: Mapped[str] = mapped_column(ForeignKey("active_substance.id"), nullable=False)

    __table_args__ = (
        UniqueConstraint("company_product_id", "active_substance_id", name="uq_company_product_active_substance"),
    )

    company_product: Mapped["CompanyProduct"] = relationship(
        "CompanyProduct", back_populates="active_substances", 
        foreign_keys=[company_product_id]
    )
    active_substance: Mapped["ActiveSubstance"] = relationship(
        "ActiveSubstance", back_populates="company_products",
        foreign_keys=[active_substance_id]
    )