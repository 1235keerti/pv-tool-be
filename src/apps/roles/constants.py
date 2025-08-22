from enum import StrEnum


class RolesSortBy(StrEnum):
    """Define enum type for sort by options"""

    NAME_DESC = "name_desc"
    NAME_ASC = "name_asc"


class RoleMessage(StrEnum):
    """Define enum type for role message"""

    ROLE_ALREADY_EXISTS = "Role already exists!"
    ROLE_NOT_EXISTS = "Role does not exists!"
    ROLE_ASSIGNED_FOUND = "Role assigned to user.You are Not allow to delete"
    ROLE_LOCKED = (
        "Cannot update locked role. This role is protected from modifications."
    )


MISSING_MODULE_PERMISSIONS = "At least one module permission is required"

SUPER_ADMIN_ROLE_SLUG = "super-admin"
