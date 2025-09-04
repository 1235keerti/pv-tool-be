from typing import Optional

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.case.models.case import Case
from apps.case.types.common_types import ReporterTypeEnums
from apps.master_modules.models.setup import LookupValuesModel
from core.db import Base
from core.utils.mixins import TimeStampMixin, ULIDPrimaryKeyMixin, UserMixin


class ReporterInfoModel(Base, ULIDPrimaryKeyMixin, TimeStampMixin, UserMixin):
    """Model for reporter information."""

    __tablename__ = "reporters"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"))
    role: Mapped[str | None] = mapped_column(String(128))
    primary_reporter: Mapped[bool] = mapped_column(Boolean, default=False)
    do_not_report_name: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_to_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    primary_source_req_submission: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str | None] = mapped_column(String(32))
    last_name: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(64))
    middle_initial: Mapped[str | None] = mapped_column(String(32))
    is_health_care_professional: Mapped[bool] = mapped_column(Boolean, default=False)
    is_hcp_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    hospital_org_name: Mapped[str | None] = mapped_column(String(128))
    highest_qualification: Mapped[str | None] = mapped_column(String(64))
    department: Mapped[str | None] = mapped_column(String(64))
    other_health_care_professional: Mapped[str | None] = mapped_column(String(128))
    address: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(64))
    state: Mapped[str | None] = mapped_column(String(64))
    zip_code: Mapped[str | None] = mapped_column(String(32))
    residence_phone: Mapped[str | None] = mapped_column(String(32))
    office_phone: Mapped[str | None] = mapped_column(String(32))
    fax_no: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(128))
    spain_state: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_reporters_spain_state")
    )
    country: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_reporters_country")
    )
    sex: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_reporters_sex")
    )
    reporter_type: Mapped[str | None] = mapped_column(
        ForeignKey("lookup_values_model.id", name="fk_reporters_reporter_type")
    )

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="reporters")
    spain_state_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[spain_state], lazy="joined"
    )
    country_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[country], lazy="joined"
    )
    sex_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[sex], lazy="joined"
    )
    reporter_type_lookup: Mapped["LookupValuesModel"] = relationship(
        "LookupValuesModel", foreign_keys=[reporter_type], lazy="joined"
    )

    @classmethod
    async def create(
        cls,
        case_id: str,
        role: ReporterTypeEnums = None,
        primary_reporter: bool = False,
        do_not_report_name: bool = False,
        consent_to_contact: bool = False,
        primary_source_req_submission: bool = False,
        title: Optional[str] = None,
        last_name: Optional[str] = None,
        first_name: Optional[str] = None,
        middle_initial: Optional[str] = None,
        is_health_care_professional: bool = False,
        is_hcp_manual: bool = False,
        hospital_org_name: Optional[str] = None,
        highest_qualification: Optional[str] = None,
        department: Optional[str] = None,
        other_health_care_professional: Optional[str] = None,
        address: Optional[str] = None,
        city: Optional[str] = None,
        state: Optional[str] = None,
        zip_code: Optional[str] = None,
        residence_phone: Optional[str] = None,
        office_phone: Optional[str] = None,
        fax_no: Optional[str] = None,
        email: Optional[str] = None,
        spain_state: Optional[str] = None,
        country: Optional[str] = None,
        sex: Optional[str] = None,
        reporter_type: Optional[str] = None,
    ) -> "ReporterInfoModel":
        """Create a new reporter info entry.

        Args:
            case_id: The ID of the case this reporter belongs to
            role: The role of the reporter (should match ReporterTypeEnums)
            primary_reporter: Whether this is the primary reporter
            do_not_report_name: Whether to exclude reporter name from reports
            consent_to_contact: Whether reporter consents to being contacted
            primary_source_req_submission: Whether primary source requested submission
            title: Reporter's title
            last_name: Reporter's last name
            first_name: Reporter's first name
            middle_initial: Reporter's middle initial
            is_health_care_professional: Whether reporter is a healthcare professional
            is_hcp_manual: Whether HCP status was manually set
            hospital_org_name: Hospital or organization name
            highest_qualification: Reporter's highest qualification
            department: Reporter's department
            other_health_care_professional: Other healthcare professional details
            address: Reporter's address
            city: Reporter's city
            state: Reporter's state
            zip_code: Reporter's zip code
            residence_phone: Reporter's residence phone
            office_phone: Reporter's office phone
            fax_no: Reporter's fax number
            email: Reporter's email
            spain_state: ID of spain state from lookup values
            country: ID of country from lookup values
            sex: ID of sex from lookup values
            reporter_type: ID of reporter type from lookup values

        Returns:
            The created reporter info model instance
        """

        return cls(
            case_id=case_id,
            role=role,
            primary_reporter=primary_reporter,
            do_not_report_name=do_not_report_name,
            consent_to_contact=consent_to_contact,
            primary_source_req_submission=primary_source_req_submission,
            title=title,
            last_name=last_name,
            first_name=first_name,
            middle_initial=middle_initial,
            is_health_care_professional=is_health_care_professional,
            is_hcp_manual=is_hcp_manual,
            hospital_org_name=hospital_org_name,
            highest_qualification=highest_qualification,
            department=department,
            other_health_care_professional=other_health_care_professional,
            address=address,
            city=city,
            state=state,
            zip_code=zip_code,
            residence_phone=residence_phone,
            office_phone=office_phone,
            fax_no=fax_no,
            email=email,
            spain_state=spain_state,
            country=country,
            sex=sex,
            reporter_type=reporter_type,
        )
