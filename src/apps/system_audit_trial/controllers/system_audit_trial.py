from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from fastapi_pagination import Params

from apps.system_audit_trial.constants import AuditLogModule, AuditLogOperationType
from apps.system_audit_trial.schemas import AuditLogsListResponse
from apps.system_audit_trial.services import SystemAuditTrialService
from apps.users.utils import permission_required
from constants import DATETIME_FILENAME
from core.utils.schema import BaseResponse

router = APIRouter(prefix="/system-audit-trail", tags=["System Audit Trail"])


@router.get(
    "/audit-logs",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse[AuditLogsListResponse],
    name="Get Audit Logs",
    description="Get paginated audit logs with filters and field changes",
    operation_id="get-audit-logs",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def get_audit_logs(
    param: Annotated[Params, Depends()],
    from_date: Annotated[datetime, Query(description="Start date (YYYY-MM-DD)")],
    to_date: Annotated[datetime, Query(description="End date (YYYY-MM-DD)")],
    module_name: Annotated[
        AuditLogModule | None, Query(description="Filter by module name")
    ] = None,
    operation_type: Annotated[
        AuditLogOperationType | None, Query(description="Filter by operation type")
    ] = None,
    from_user_id: Annotated[str | None, Query(description="Filter by user ID")] = None,
    record_id: Annotated[str | None, Query(description="Filter by record ID")] = None,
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
        record_id: Filter by record ID
        param: Pagination parameters including page number and size
        service: SystemAuditTrialService instance

    Returns:
        Paginated list of audit sessions with field changes

    Example:
        GET /system_audit_trial/audit-logs?from_date=2024-01-01&module_name=Users&page=1&page_size=20
    """
    # Get audit logs
    audit_logs_page = await service.get_audit_logs(
        from_date=from_date,
        to_date=to_date,
        module_name=module_name,
        operation_type=operation_type,
        from_user_id=from_user_id,
        record_id=record_id,
        params=param,
    )

    return BaseResponse(data=audit_logs_page)


@router.get(
    "/audit-logs/export",
    status_code=status.HTTP_200_OK,
    name="Export Audit Logs",
    description="Export audit logs to PDF format with filters",
    operation_id="export-audit-logs",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def export_audit_logs(
    from_date: Annotated[datetime, Query(description="Start date (YYYY-MM-DD)")],
    to_date: Annotated[datetime, Query(description="End date (YYYY-MM-DD)")],
    module_name: Annotated[
        AuditLogModule | None, Query(description="Filter by module name")
    ] = None,
    operation_type: Annotated[
        AuditLogOperationType | None, Query(description="Filter by operation type")
    ] = None,
    from_user_id: Annotated[str | None, Query(description="Filter by user ID")] = None,
    record_id: Annotated[str | None, Query(description="Filter by record ID")] = None,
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
        record_id: Filter by record ID
        service: SystemAuditTrialService instance

    Returns:
        PDF file as streaming response

    Example:
        GET /system_audit_trial/audit-logs/export?from_date=2024-01-01&module_name=Users
    """

    # Export audit logs to PDF
    pdf_bytes = await service.export_audit_logs(
        from_date=from_date,
        to_date=to_date,
        module_name=module_name,
        operation_type=operation_type,
        from_user_id=from_user_id,
        record_id=record_id,
    )

    # Create filename with timestamp
    timestamp = datetime.now().strftime(DATETIME_FILENAME)
    filename = f"audit_logs_{timestamp}.pdf"

    # Return PDF as streaming response
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(pdf_bytes)),
        },
    )
