from enum import StrEnum


class ReporterTypeEnums(StrEnum):
    """Reporter type enums"""

    REPORTER = "REPORTER"
    INVESIGATOR = "INVESIGATOR"
    AUTHOR = "AUTHOR"
    PATIENT = "PATIENT"


class HealthCareProfessionalTypeEnums(StrEnum):
    """Health care professional type enums"""

    PHARMACIST = "PHARMACIST"
    DENTIST = "DENTIST"
    NURSE = "NURSE"
    PHYSICIAN = "PHYSICIAN"
    PHYSICIAN_GENERAL_PRACTICE = "PHYSICIAN(GENERAL PRACTICE)"


class CaseStatus(StrEnum):
    """Case status enums"""

    OPEN = "Open"
    CLOSED = "Closed"
    ARCHIVED = "Archived"


class CaseProcessingMethod(StrEnum):
    """Enum for case processing methods."""

    AUTOMATIC = "AUTOMATIC"
    MANUAL = "MANUAL"
