from enum import Enum

class AuditLogModule(str, Enum):
    """Audit log module."""

    USERS = "Users"
    CLIENTS = "Clients"
    ROLE = "Role"
    AER_NUMBERING = "AER Numbering"
    CODE_LIST = "Code List"
    NULLFLAVOR_LIST = "NullFlavor List"
    ACTIVE_SUBSTANCE = "Active Substance"
    COMPANY_PRODUCT = "Company Product"


class AuditLogOperationType(str, Enum):
    """Audit log operation type."""

    ADD = "Add"
    UPDATE = "Update"