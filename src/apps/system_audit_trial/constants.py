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


# Predefined field name mapping
FIELD_NAME_MAPPING = {
    "is_active": "Status",
    "name": "Name",
    "slug": "Slug",
    "description": "Description",
    "file_name": "File Name",
    "reason": "Reason",
    "code": "Code",
    "first_name": "First Name",
    "last_name": "Last Name",
    "email": "Email",
    "phone": "Phone",
    "role_name": "Role Name",
    "client_name": "Client Name",
    "assignments": "Client Assignments",
    "ingredient_name": "Ingredient Name",
    "term_id": "Term ID",
    "term_version_date_number": "Term Version Date Number",
    "strength_value": "Strength Value",
    "strength_unit_id": "Strength Unit ID",
    "type_of_product": "Type Of Product",
    "product_description": "Product Description",
    "authorisation_no": "Authorisation No",
    "country_of_authorisation_id": "Country Of Authorisation ID",
    "name_of_holder": "Name Of Holder",
    "form_of_admin_id": "Form Of Admin ID",
    "approval_start_date": "Approval Start Date",
    "route_of_administration_id": "Route Of Administration ID",
    "product_authorisation": "Product Authorisation",
    "marketing_status": "Marketing Status",
    "approval_type_id": "Approval Type ID",
    "synonym": "Synonym",
    "active_substance_ids": "Active Substance IDs",
}
