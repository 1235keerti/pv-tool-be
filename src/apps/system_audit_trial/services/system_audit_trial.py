"""
Generic Audit Service for automatically tracking all API operations.
This service creates audit sessions and field changes for every POST, PUT, PATCH request.
"""

import ast
import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Annotated, Any, Dict, List
from typing import Optional
from typing import Optional as OptionalType

from fastapi import Depends, Request
from fastapi_pagination import Params
from fastapi_pagination.ext.sqlalchemy import paginate
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload
from ulid import ULID

from apps.clients.models.clients import Clients
from apps.company_product.models.active_substance import ActiveSubstance
from apps.company_product.models.company_product import CompanyProduct
from apps.roles.models.roles import Roles
from apps.system_audit_trial.constants import (
    FIELD_NAME_MAPPING,
    AuditLogModule,
    AuditLogOperationType,
)
from apps.system_audit_trial.models import AuditFieldChange, AuditSession
from apps.system_audit_trial.schemas.response import (
    AuditLogsListResponse,
    AuditRecordRef,
    AuditSessionResponse,
)
from apps.users.models.user import Users
from constants import DATETIME_READABLE
from core.common_helpers import extract_ip_address, get_operation_type
from core.db import async_session, db_session


class SystemAuditTrialService:
    """
    Generic audit service that automatically tracks all API operations.

    This service can be used as a dependency or called directly to create
    audit trails for any operation across users, clients, roles, etc.
    """

    def __init__(self, session: Annotated[AsyncSession, Depends(db_session)]) -> None:
        self.session = session

    def prettify_field_name(self, field_name: str) -> str:
        """
        Convert internal field names to user-friendly labels.
        If not found in mapping, return original.
        """
        return FIELD_NAME_MAPPING.get(field_name, field_name)

    def _format_metadata(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Handle metadata formatting for both simple values and nested structures.
        For nested structures (like role permissions), flatten them into individual field changes.
        For simple values, return empty list (handled by caller).

        Args:
            data (dict): Contains 'oldValue', 'newValue', and 'recordName'

        Returns:
            List[dict]: List of dicts with keys: 'fieldName', 'oldValue', 'newValue', 'recordName'
        """
        try:
            old_value = data.get("oldValue")
            new_value = data.get("newValue")
            record_name = data.get("recordName", "Unknown")

            # If either value is None or empty, return empty list
            if old_value is None and new_value is None:
                return []

            # Handle the case where values might be string representations of dicts
            old_dict = None
            new_dict = None

            # Try to parse old_value as dict if it's a string
            if old_value and isinstance(old_value, str):
                try:
                    old_dict = ast.literal_eval(old_value)
                except (ValueError, SyntaxError):
                    # If it's not a dict string, treat as simple value
                    old_dict = None

            # Try to parse new_value as dict if it's a string
            if new_value and isinstance(new_value, str):
                try:
                    new_dict = ast.literal_eval(new_value)
                except (ValueError, SyntaxError):
                    # If it's not a dict string, treat as simple value
                    new_dict = None

            # If both are simple values (not dicts), return empty list
            if not isinstance(old_dict, dict) and not isinstance(new_dict, dict):
                return []

            # Handle nested dictionary structures (like role permissions or media objects)
            diffs = []

            # Ensure we have dicts to work with
            if not isinstance(old_dict, dict):
                old_dict = {}
            if not isinstance(new_dict, dict):
                new_dict = {}

            all_keys = set(old_dict.keys()).union(new_dict.keys())

            for key in all_keys:
                old_item = old_dict.get(key)
                new_item = new_dict.get(key)

                # Handle different types of nested values
                if isinstance(new_item, list):
                    # For list values (like permissions), use the existing logic
                    old_permissions = (
                        set(old_item) if isinstance(old_item, list) else set()
                    )
                    new_permissions = (
                        set(new_item) if isinstance(new_item, list) else set()
                    )

                    if key not in old_dict:
                        # Newly added module
                        diffs.append(
                            {
                                "fieldName": self.prettify_field_name(key),
                                "oldValue": "",
                                "newValue": str(sorted(new_item)),
                                "recordName": record_name,
                            }
                        )
                    elif key not in new_dict:
                        # Removed module
                        diffs.append(
                            {
                                "fieldName": self.prettify_field_name(key),
                                "oldValue": str(sorted(old_item)),
                                "newValue": "",
                                "recordName": record_name,
                            }
                        )
                    elif old_permissions != new_permissions:
                        # Permissions changed
                        diffs.append(
                            {
                                "fieldName": self.prettify_field_name(key),
                                "oldValue": str(sorted(old_item)),
                                "newValue": str(sorted(new_item)),
                                "recordName": record_name,
                            }
                        )
                else:
                    # For simple values (like file_name, file_path), just compare them
                    if old_item != new_item:
                        diffs.append(
                            {
                                "fieldName": self.prettify_field_name(key),
                                "oldValue": (
                                    str(old_item) if old_item is not None else ""
                                ),
                                "newValue": (
                                    str(new_item) if new_item is not None else ""
                                ),
                                "recordName": record_name,
                            }
                        )

            return diffs

        except Exception as e:
            print(f"[ERROR] Failed to compare permissions: {e}")
            return []

    def _create_field_changes_metadata(
        self,
        old_data: Optional[Dict[str, Any]] = None,
        new_data: Optional[Dict[str, Any]] = None,
        record_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Create metadata JSON for field changes.

        Args:
            old_data: Previous data (for updates)
            new_data: New data (for creates/updates)
            record_name: Name of the record being modified

        Returns:
            List of field changes metadata
        """
        field_changes = []

        if old_data is None and new_data is not None:
            # This is a CREATE operation
            for field_name, new_value in new_data.items():
                if new_value is not None:  # Only track non-null values
                    # Check if this is a nested structure that should be flattened
                    if isinstance(new_value, dict):
                        # Skip creating the parent field entry, only create flattened entries
                        field_changes.extend(
                            self._format_metadata(
                                {
                                    "oldValue": None,
                                    "newValue": str(new_value),
                                    "recordName": record_name,
                                }
                            )
                        )
                    else:
                        # Simple value - create normal field change
                        field_changes.append(
                            {
                                "fieldName": self.prettify_field_name(field_name),
                                "oldValue": None,
                                "newValue": str(new_value),
                                "recordName": record_name,
                            }
                        )

        elif old_data is not None and new_data is not None:
            # This is an UPDATE operation
            all_fields = set(old_data.keys()) | set(new_data.keys())

            for field_name in all_fields:
                old_value = old_data.get(field_name)
                new_value = new_data.get(field_name)

                # Only track if there's an actual change
                if old_value != new_value:
                    # Check if this is a nested structure that should be flattened
                    if isinstance(new_value, dict) or isinstance(old_value, dict):
                        # Skip creating the parent field entry, only create flattened entries
                        field_changes.extend(
                            self._format_metadata(
                                {
                                    "oldValue": (
                                        str(old_value)
                                        if old_value is not None
                                        else None
                                    ),
                                    "newValue": (
                                        str(new_value)
                                        if new_value is not None
                                        else None
                                    ),
                                    "recordName": record_name,
                                }
                            )
                        )
                    else:
                        # Simple value - create normal field change
                        field_changes.append(
                            {
                                "fieldName": self.prettify_field_name(field_name),
                                "oldValue": (
                                    str(old_value) if old_value is not None else None
                                ),
                                "newValue": (
                                    str(new_value) if new_value is not None else None
                                ),
                                "recordName": record_name,
                            }
                        )

        return field_changes

    async def create_audit_trail(
        self,
        request: Request,
        from_user_id: str,
        record_id: Optional[str] = None,
        session_record_name: Optional[str] = None,
        module_name: AuditLogModule = AuditLogModule.USERS,
        old_data: Optional[Dict[str, Any]] = None,
        new_data: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        record_name: Optional[str] = None,
    ) -> AuditSession:
        """
        Create a complete audit trail for an operation.

        Args:
            request: FastAPI request object
            from_user_id: ID of the user performing the operation
            record_id: ID of the user being affected (if applicable)
            session_record_name: Name of the record being modified
            module_name: Name of the module being operated on
            old_data: Previous data (for updates)
            new_data: New data (for creates/updates)
            reason: Reason for the operation (from request body)
            record_name: Name of the record being modified

        Returns:
            Created AuditSession object
        """

        # Session ID
        session_id = str(ULID())

        # Extract operation details
        operation_type = get_operation_type(request.method)
        ip_address = extract_ip_address(request)

        # Create audit session
        audit_session = AuditSession(
            id=session_id,
            record_id=record_id,
            session_record_name=session_record_name,
            module_name=module_name,
            operation_type=operation_type,
            reason=reason,
            date_of_operation=datetime.now(timezone.utc),
            ip_address=ip_address,
            created_by=from_user_id,
            updated_by=from_user_id,
        )

        # Create field changes metadata
        field_changes_metadata = self._create_field_changes_metadata(
            old_data=old_data, new_data=new_data, record_name=record_name
        )

        # Create audit field change
        audit_field_change = AuditFieldChange(
            audit_session_id=session_id,
            meta_data=field_changes_metadata,
            created_by=from_user_id,
            updated_by=from_user_id,
        )

        try:
            # Always create a new session for audit trail to avoid conflicts
            async with async_session() as new_session:
                new_session.add(audit_session)
                new_session.add(audit_field_change)
                await new_session.commit()

        except Exception as e:
            # Log the error but don't fail the main operation
            import logging

            logger = logging.getLogger(__name__)
            logger.error(f"Failed to create audit trail: {str(e)}")
            # Return the audit session object even if saving failed
            return audit_session

        return audit_session

    async def _fetch_audit_logs(
        self,
        from_date: OptionalType[datetime] = None,
        to_date: OptionalType[datetime] = None,
        module_name: OptionalType[str | None] = None,
        operation_type: OptionalType[str] = None,
        from_user_id: OptionalType[str] = None,
        record_id: OptionalType[str] = None,
        params: OptionalType[Params] = None,
    ):
        """
        Internal method to fetch audit logs with filters.

        Args:
            from_date: Start date for filtering
            to_date: End date for filtering
            module_name: Filter by module name
            operation_type: Filter by operation type
            from_user_id: Filter by user who performed the operation
            params: Pagination parameters

        Returns:
            Page of audit sessions
        """
        # Build base query
        query = select(AuditSession).options(
            selectinload(AuditSession.field_changes),
            selectinload(AuditSession.created_by_user).options(
                load_only(Users.id, Users.email)
            ),
        )

        # Apply filters
        filters = []

        if from_date:
            filters.append(AuditSession.date_of_operation >= from_date)

        if to_date:
            # Add one day to include the entire end date
            to_date_plus_one = to_date + timedelta(days=1)
            filters.append(AuditSession.date_of_operation < to_date_plus_one)

        if module_name:
            filters.append(AuditSession.module_name == module_name.value)

        if operation_type:
            filters.append(AuditSession.operation_type == operation_type.value)

        if from_user_id:
            filters.append(AuditSession.created_by == from_user_id)

        if record_id:
            filters.append(AuditSession.record_id == record_id)

        if filters:
            query = query.where(and_(*filters))

        if module_name == AuditLogModule.CLIENTS:
            query = query.options(
                selectinload(AuditSession.client_ref).options(
                    load_only(Clients.id, Clients.name)
                )
            )
        elif module_name == AuditLogModule.USERS:
            query = query.options(
                selectinload(AuditSession.user_ref).options(
                    load_only(Users.id, Users.email)
                )
            )
        elif module_name == AuditLogModule.ROLE:
            query = query.options(
                selectinload(AuditSession.role_ref).options(
                    load_only(Roles.id, Roles.name)
                )
            )
        elif module_name == AuditLogModule.ACTIVE_SUBSTANCE:
            query = query.options(
                selectinload(AuditSession.active_substance_ref).options(
                    load_only(ActiveSubstance.id, ActiveSubstance.slug)
                )
            )
        elif module_name == AuditLogModule.COMPANY_PRODUCT:
            query = query.options(
                selectinload(AuditSession.company_product_ref).options(
                    load_only(CompanyProduct.id, CompanyProduct.slug)
                )
            )
        else:
            # If module name is not provided, load all module references
            query = query.options(
                selectinload(AuditSession.client_ref).options(
                    load_only(Clients.id, Clients.name)
                ),
                selectinload(AuditSession.user_ref).options(
                    load_only(Users.id, Users.email)
                ),
                selectinload(AuditSession.role_ref).options(
                    load_only(Roles.id, Roles.name)
                ),
                selectinload(AuditSession.active_substance_ref).options(
                    load_only(ActiveSubstance.id, ActiveSubstance.slug)
                ),
                selectinload(AuditSession.company_product_ref).options(
                    load_only(CompanyProduct.id, CompanyProduct.slug)
                ),
            )

        # ... add more as you introduce refs

        # Order by date (newest first)
        query = query.order_by(AuditSession.date_of_operation.desc())

        if params:
            return await paginate(self.session, query, params)
        else:
            # Get all results without pagination
            result = await self.session.execute(query)
            audit_sessions = result.scalars().unique().all()
            return audit_sessions

    async def get_audit_logs(
        self,
        from_date: datetime,
        to_date: datetime,
        module_name: AuditLogModule | None = None,
        operation_type: OptionalType[AuditLogOperationType] = None,
        from_user_id: OptionalType[str] = None,
        record_id: OptionalType[str] = None,
        params: OptionalType[Params] = None,
    ) -> AuditLogsListResponse:
        """
        Get paginated audit logs with filters.

        Args:
            from_date: Start date for filtering
            to_date: End date for filtering
            module_name: Filter by module name
            operation_type: Filter by operation type
            from_user_id: Filter by user who performed the operation
            record_id: Filter by record ID
            params: Pagination parameters

        Returns:
            Paginated audit sessions with field changes
        """
        audit_logs_page = await self._fetch_audit_logs(
            from_date=from_date,
            to_date=to_date,
            module_name=module_name,
            operation_type=operation_type,
            from_user_id=from_user_id,
            record_id=record_id,
            params=params,
        )

        return AuditLogsListResponse(
            items=[
                AuditSessionResponse(
                    id=audit_log.id,
                    record_details=self._get_record_ref(audit_log),
                    from_user_id=audit_log.created_by_user.email,
                    module_name=audit_log.module_name,
                    operation_type=audit_log.operation_type,
                    reason=audit_log.reason,
                    date_of_operation=audit_log.date_of_operation,
                    ip_address=audit_log.ip_address,
                    field_changes=audit_log.field_changes.meta_data or [],
                )
                for audit_log in audit_logs_page.items
            ],
            total=audit_logs_page.total,
            page=audit_logs_page.page,
            size=audit_logs_page.size,
            pages=audit_logs_page.pages,
        )

    def _get_record_ref(self, audit_log: AuditSession) -> AuditRecordRef:
        """
        Get the record reference for an audit log.

        Args:
            audit_log: The audit log to get the record reference for

        Returns:
            The record reference for the audit log
        """
        if audit_log.module_name == AuditLogModule.CLIENTS and audit_log.client_ref:
            return AuditRecordRef(
                id=audit_log.record_id, name=audit_log.client_ref.name
            )
        elif audit_log.module_name == AuditLogModule.USERS and audit_log.user_ref:
            return AuditRecordRef(id=audit_log.record_id, name=audit_log.user_ref.email)
        elif audit_log.module_name == AuditLogModule.ROLE and audit_log.role_ref:
            return AuditRecordRef(id=audit_log.record_id, name=audit_log.role_ref.name)
        elif (
            audit_log.module_name == AuditLogModule.ACTIVE_SUBSTANCE
            and audit_log.active_substance_ref
        ):
            return AuditRecordRef(
                id=audit_log.record_id, name=audit_log.active_substance_ref.slug
            )
        elif (
            audit_log.module_name == AuditLogModule.COMPANY_PRODUCT
            and audit_log.company_product_ref
        ):
            return AuditRecordRef(
                id=audit_log.record_id, name=audit_log.company_product_ref.slug
            )
        else:
            return None

    async def export_audit_logs(
        self,
        from_date: datetime,
        to_date: datetime,
        module_name: AuditLogModule | None = None,
        operation_type: OptionalType[AuditLogOperationType] = None,
        from_user_id: OptionalType[str] = None,
        record_id: OptionalType[str] = None,
    ) -> bytes:
        """
        Export audit logs to PDF format.

        Args:
            from_date: Start date for filtering
            to_date: End date for filtering
            module_name: Filter by module name
            operation_type: Filter by operation type
            from_user_id: Filter by user who performed the operation
            record_id: Filter by record ID

        Returns:
            PDF file as bytes
        """
        # Fetch all audit logs without pagination
        audit_sessions = await self._fetch_audit_logs(
            from_date=from_date,
            to_date=to_date,
            module_name=module_name,
            operation_type=operation_type,
            from_user_id=from_user_id,
            record_id=record_id,
        )

        # Generate PDF
        return await self._generate_audit_pdf(audit_sessions)

    async def _generate_audit_pdf(self, audit_sessions):
        """
        Generate a PDF report for audit sessions.

        Args:
            audit_sessions: List of audit sessions to include in the report

        Returns:
            PDF file as bytes
        """
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=landscape(A4),
            rightMargin=20,
            leftMargin=20,
            topMargin=30,
            bottomMargin=20,
        )
        story = []

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "TitleStyle",
            parent=styles["Heading1"],
            fontSize=18,
            alignment=1,
            spaceAfter=25,
        )
        header_style = ParagraphStyle(
            "HeaderStyle",
            parent=styles["Heading2"],
            fontSize=14,
            textColor=colors.darkblue,
            spaceAfter=15,
        )
        field_header_style = ParagraphStyle(
            "FieldHeaderStyle",
            parent=styles["Heading4"],
            fontSize=11,
            textColor=colors.darkgreen,
            spaceAfter=8,
        )
        wrap_style = ParagraphStyle("WrapStyle", fontSize=9, leading=11)
        normal_style = styles["Normal"]

        story.append(Paragraph("System Audit Trail Report", title_style))
        story.append(Spacer(1, 15))
        story.append(
            Paragraph(
                f"Total Audit Sessions: {len(audit_sessions)}", styles["Heading3"]
            )
        )
        story.append(Spacer(1, 20))

        for i, session in enumerate(audit_sessions, 1):
            session_flow = []
            session_flow.append(Paragraph(f"Session {i}", header_style))

            record_name = self._get_record_ref(session)
            session_info = [
                [
                    "Session ID",
                    session.id,
                    "From User ID",
                    session.created_by_user.email,
                ],
                [
                    "Record Name",
                    record_name.name if record_name else "N/A",
                    "Module",
                    session.module_name,
                ],
                [
                    "Operation",
                    session.operation_type,
                    "Reason",
                    session.reason or "N/A",
                ],
                [
                    "Date",
                    session.date_of_operation.strftime(DATETIME_READABLE),
                    "IP Address",
                    session.ip_address or "N/A",
                ],
            ]

            # 4 columns: Label, Value, Label, Value
            col_widths = [2.0 * inch, 3.25 * inch, 2.0 * inch, 3.25 * inch]

            session_table = Table(session_info, colWidths=col_widths, hAlign="LEFT")
            session_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (0, -1), colors.darkgrey),
                        ("BACKGROUND", (2, 0), (2, -1), colors.darkgrey),
                        ("TEXTCOLOR", (0, 0), (0, -1), colors.black),
                        ("TEXTCOLOR", (2, 0), (2, -1), colors.black),
                        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                        ("ALIGN", (0, 0), (0, -1), "RIGHT"),
                        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                        ("ALIGN", (1, 0), (1, -1), "LEFT"),
                        ("ALIGN", (3, 0), (3, -1), "LEFT"),
                        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                        ("FONTNAME", (3, 0), (3, -1), "Helvetica"),
                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            session_flow.append(session_table)
            session_flow.append(Spacer(1, 15))

            if session.field_changes:
                session_flow.append(Paragraph("Field Changes:", field_header_style))

                all_field_changes = session.field_changes.meta_data or []
                if all_field_changes:
                    field_table_data = [
                        [
                            Paragraph("<b>Field Name</b>", wrap_style),
                            Paragraph("<b>Old Value</b>", wrap_style),
                            Paragraph("<b>New Value</b>", wrap_style),
                            Paragraph("<b>Record Name</b>", wrap_style),
                        ]
                    ]

                    for change in all_field_changes:
                        field_name = self.prettify_field_name(
                            change.get("fieldName", "Unknown")
                        )
                        old_value = change.get("oldValue")
                        new_value = change.get("newValue")
                        record_name = change.get("recordName", "N/A")

                        def format_json(value):
                            """
                            Format JSON values for display.
                            """
                            if value is not None:
                                try:
                                    if isinstance(value, str) and value.startswith("{"):
                                        obj = json.loads(value.replace("'", '"'))
                                        return (
                                            "{ "
                                            + ", ".join(
                                                f"{k}: {v}" for k, v in obj.items()
                                            )
                                            + " }"
                                        )
                                    return str(value)
                                except:
                                    return str(value)
                            return "N/A"

                        old_val_str = format_json(old_value)
                        new_val_str = format_json(new_value)

                        field_table_data.append(
                            [
                                Paragraph(field_name, wrap_style),
                                Paragraph(old_val_str, wrap_style),
                                Paragraph(new_val_str, wrap_style),
                                Paragraph(record_name, wrap_style),
                            ]
                        )

                    field_col_widths = [1.5 * inch, 3.0 * inch, 3.0 * inch, 3.0 * inch]

                    field_table = Table(
                        field_table_data, colWidths=field_col_widths, hAlign="LEFT"
                    )
                    field_table.setStyle(
                        TableStyle(
                            [
                                ("BACKGROUND", (0, 0), (-1, 0), colors.lightblue),
                                ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                                ("FONTSIZE", (0, 0), (-1, 0), 10),
                                ("FONTSIZE", (0, 1), (-1, -1), 9),
                                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                                ("ALIGN", (0, 1), (-1, -1), "LEFT"),
                                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                                ("TOPPADDING", (0, 0), (-1, -1), 4),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                                (
                                    "ROWBACKGROUNDS",
                                    (0, 1),
                                    (-1, -1),
                                    [colors.white, colors.whitesmoke],
                                ),
                            ]
                        )
                    )

                    session_flow.append(field_table)
                    session_flow.append(Spacer(1, 15))

            story.append(KeepTogether(session_flow))

            if i < len(audit_sessions):
                story.append(Paragraph("─" * 200, normal_style))
                story.append(Spacer(1, 20))

        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
