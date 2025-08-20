from typing import Annotated
from datetime import datetime
from fastapi import APIRouter, Depends, status, Query, HTTPException
from fastapi.responses import StreamingResponse
from fastapi_pagination import Params

from apps.system_audit_trial.schemas import AuditLogsListResponse
from apps.system_audit_trial.services import SystemAuditTrialService
from apps.system_audit_trial.constants import AuditLogModule, AuditLogOperationType

from core.utils.schema import BaseResponse

router = APIRouter(prefix="/system_audit_trial", tags=["system_audit_trial"])


@router.get(
    "/audit-logs",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[AuditLogsListResponse],
    name="Get Audit Logs",
    description="Get paginated audit logs with filters and field changes",
)
async def get_audit_logs(
    param: Annotated[Params, Depends()],
    from_date: Annotated[str, Query(description="Start date (YYYY-MM-DD)")],
    to_date: Annotated[str, Query(description="End date (YYYY-MM-DD)")],
    module_name: Annotated[AuditLogModule, Query(description="Filter by module name")],
    operation_type: Annotated[AuditLogOperationType | None, Query(description="Filter by operation type")] = None,
    from_user_id: Annotated[str | None, Query(description="Filter by user ID")] = None,
    to_user_id: Annotated[str | None, Query(description="Filter by user ID")] = None,
    service: Annotated[SystemAuditTrialService, Depends()] = None,
) -> BaseResponse[AuditLogsListResponse]:
    """
    Get paginated audit logs with optional filters.
    
    This endpoint returns audit logs with field changes, supporting filtering by:
    - Date range (from_date to to_date)
    - Module name
    - Operation type
    - User who performed the operation
    
    Args:
        from_date: Start date for filtering (YYYY-MM-DD format)
        to_date: End date for filtering (YYYY-MM-DD format)
        module_name: Filter by module name (e.g., "Users", "Clients", "Roles")
        operation_type: Filter by operation type (e.g., "Add", "Update", "Delete")
        from_user_id: Filter by user who performed the operation
        to_user_id: Filter by user who received the operation
        param: Pagination parameters including page number and size
        service: SystemAuditTrialService instance
        
    Returns:
        Paginated list of audit sessions with field changes
        
    Example:
        GET /system_audit_trial/audit-logs?from_date=2024-01-01&module_name=Users&page=1&page_size=20
    """
    # Parse dates if provided
    parsed_from_date = None
    parsed_to_date = None
    
    if from_date:
        try:
            parsed_from_date = datetime.strptime(from_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid from_date format. Use YYYY-MM-DD")
    
    if to_date:
        try:
            parsed_to_date = datetime.strptime(to_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid to_date format. Use YYYY-MM-DD")
    
    # Get audit logs
    audit_logs_page = await service.get_audit_logs(
        from_date=parsed_from_date,
        to_date=parsed_to_date,
        module_name=module_name,
        operation_type=operation_type,
        from_user_id=from_user_id,
        to_user_id=to_user_id,
        params=param
    )
    
    return BaseResponse(data=audit_logs_page)


@router.get(
    "/audit-logs/export",
    status_code=status.HTTP_200_OK,
    name="Export Audit Logs",
    description="Export audit logs to PDF format with filters",
)
async def export_audit_logs(
    from_date: Annotated[str, Query(description="Start date (YYYY-MM-DD)")],
    to_date: Annotated[str, Query(description="End date (YYYY-MM-DD)")],
    module_name: Annotated[AuditLogModule, Query(description="Filter by module name")],
    operation_type: Annotated[AuditLogOperationType | None, Query(description="Filter by operation type")] = None,
    from_user_id: Annotated[str | None, Query(description="Filter by user ID")] = None,
    to_user_id: Annotated[str | None, Query(description="Filter by user ID")] = None,
    service: Annotated[SystemAuditTrialService, Depends()] = None,
) -> StreamingResponse:
    """
    Export audit logs to PDF format with optional filters.
    
    This endpoint exports audit logs to a PDF file, supporting the same filters as the GET endpoint.
    Each page of the PDF contains details of one audit session with all field changes.
    
    Args:
        from_date: Start date for filtering (YYYY-MM-DD format)
        to_date: End date for filtering (YYYY-MM-DD format)
        module_name: Filter by module name (e.g., "Users", "Clients", "Roles")
        operation_type: Filter by operation type (e.g., "Add", "Update", "Delete")
        from_user_id: Filter by user who performed the operation
        to_user_id: Filter by user who received the operation
        service: SystemAuditTrialService instance
        
    Returns:
        PDF file as streaming response
        
    Example:
        GET /system_audit_trial/audit-logs/export?from_date=2024-01-01&module_name=Users
    """
    # Parse dates if provided
    parsed_from_date = None
    parsed_to_date = None
    
    if from_date:
        try:
            parsed_from_date = datetime.strptime(from_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid from_date format. Use YYYY-MM-DD")
    
    if to_date:
        try:
            parsed_to_date = datetime.strptime(to_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid to_date format. Use YYYY-MM-DD")
    
    # Export audit logs to PDF
    pdf_bytes = await service.export_audit_logs(
        from_date=parsed_from_date,
        to_date=parsed_to_date,
        module_name=module_name,
        operation_type=operation_type,
        from_user_id=from_user_id,
        to_user_id=to_user_id
    )
    
    # Create filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"audit_logs_{timestamp}.pdf"
    
    # Return PDF as streaming response
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(pdf_bytes))
        }
    )

