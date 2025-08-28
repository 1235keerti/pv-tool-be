from typing import TYPE_CHECKING, List

from apps.clients.models import Clients
from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin

if TYPE_CHECKING:
    from apps.company_product.models.company_product import CompanyProduct
    from apps.master_modules.models.setup import LookupValuesModel


class ActiveSubstance(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for representing Active Substance information.

    Attributes:
        ingredient_name (str): The active substance's ingredient name.
        term_id (str): The active substance's term id.
        term_version_date_number (str): The active substance's term version date/number.
        strength_value (str): The active substance's strength value.
        strength_unit_id (str): The active substance's strength unit ID (foreign key to lookup_values_model).
        slug (str): Unique slug generated from ingredient_name, term_id, and strength_value.
        is_active (bool): The active substance's active status.
    """

    __tablename__ = "active_substance"

    ingredient_name: Mapped[str] = mapped_column(String(255), nullable=False)
    term_id: Mapped[str] = mapped_column(String(255), nullable=False)
    term_version_date_number: Mapped[str] = mapped_column(String(255), nullable=False)
    strength_value: Mapped[str] = mapped_column(String(255), nullable=False)
    strength_unit_id: Mapped[str] = mapped_column(
        ForeignKey("lookup_values_model.id"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)

    # Relationships
    strength_unit: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", back_populates="active_substances"
    )
    client: Mapped["Clients"] = relationship("Clients", lazy="raise_on_sql")

    # back-populate many-to-many
    company_products: Mapped[List["CompanyProduct"]] = relationship(
        "CompanyProduct",
        secondary="company_product_active_substance_link",
        back_populates="active_substances",
        lazy="selectin",
    )

    # Unique constraint for ingredient_name, term_id, and strength_value combination
    __table_args__ = (
        UniqueConstraint(
            "ingredient_name",
            "term_id",
            "strength_value",
            name="uq_active_substance_ingredient_term_strength",
        ),
    )
