from pydantic import Field
from typing import Optional
from datetime import datetime
from core.utils import CamelCaseModel


class AuditLogsFilterRequest(CamelCaseModel):
    """Schema for filtering audit logs."""
    
    from_date: Optional[datetime] = Field(None, description="Start date for filtering (ISO format)")
    to_date: Optional[datetime] = Field(None, description="End date for filtering (ISO format)")
    module_name: Optional[str] = Field(None, description="Filter by module name")
    operation_type: Optional[str] = Field(None, description="Filter by operation type")
    from_user_id: Optional[str] = Field(None, description="Filter by user who performed the operation")
