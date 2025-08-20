from pydantic import Field
from datetime import datetime
from typing import Optional, List, Dict, Any

from core.utils.schema import CamelCaseModel
from apps.system_audit_trial.constants import AuditLogModule, AuditLogOperationType


class AuditSessionResponse(CamelCaseModel):
    """Schema for audit session details."""
    
    id: str = Field(..., description="Audit session ID")
    from_user_id: str = Field(..., description="User who performed the operation")
    to_user_id: Optional[str] = Field(None, description="User affected by the operation")
    module_name: AuditLogModule = Field(..., description="Module where operation occurred")
    operation_type: AuditLogOperationType = Field(..., description="Type of operation performed")
    reason: Optional[str] = Field(None, description="Reason for the operation")
    date_of_operation: datetime = Field(..., description="When the operation occurred")
    ip_address: Optional[str] = Field(None, description="IP address of the user")
    field_changes: List[Dict[str, Any]] = Field(..., description="Field changes metadata")


class AuditLogsListResponse(CamelCaseModel):
    """Schema for paginated audit logs response."""
    
    items: List[AuditSessionResponse] = Field(..., description="List of audit sessions")
    total: int = Field(..., description="Total number of audit sessions")
    page: int = Field(..., description="Current page number")
    size: int = Field(..., description="Page size")
    pages: int = Field(..., description="Total number of pages")

