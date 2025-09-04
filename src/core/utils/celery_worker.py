import asyncio
import traceback
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Optional

import sentry_sdk
from celery import Celery
from fastapi import UploadFile
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.redis import RedisIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from ulid import ULID

from apps.ai_extraction.services.audit_logger import AuditLogger
from apps.case.exceptions import NoActiveConfigurationError
from apps.case.services.case_service import CaseService
from apps.case.types.common_types import CaseProcessingMethod
from apps.document_intake.models.document_intake import (
    DocumentIntakeHistory,
    DocumentIntakeSource,
    DocumentIntakeStatus,
)
from apps.document_intake.services.document_intake_service import DocumentIntakeService
from apps.media.constants import MediaType
from apps.media.models.media import Media
from config import settings
from constants.messages import NO_ATTACHMENT_FOUND_IN_EMAIL
from core.common_helpers import (
    capture_exception,
    fetch_mail_box_config,
    fetch_outlook_settings,
    update_last_execution_date,
)
from core.db import async_session, redis
from core.exceptions import CustomException
from core.types import DocumentType, FrequencyType, IntakeBy, Providers
from core.utils.email_utils import fetch_email_outlook

celery_app = Celery(
    "tasks", broker=settings.CELERY_BROKER_URL, backend=settings.CELERY_RESULT_BACKEND
)

celery_app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    worker_pool_restarts=True,
    worker_concurrency=5,
)

# Update task routes
celery_app.conf.task_routes = {
    "core.utils.celery_worker.pooling_mail_box": "main-queue",
    "core.utils.celery_worker.process_email_content": "main-queue",
    "core.utils.celery_worker.process_case_intake_file": "main-queue",
    "core.utils.celery_worker.cleanup_intake_files": "main-queue",
}


def get_or_create_event_loop():
    """Get or create an event loop.

    Returns:
        asyncio.AbstractEventLoop: A running event loop
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError
    except (RuntimeError, AttributeError):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop


if settings.ACTIVATE_WORKER_SENTRY is True:

    def init_sentry():
        """Initialize Sentry for error tracking in Celery worker."""

        def before_send(*args):
            """Function to process data before sending to Sentry.

            Args:
                *args: Variable length argument list.

            Returns:
                The processed event data.
            """
            event, _ = args

            exc = event.get("exception")

            if isinstance(exc, CustomException):
                return None
            return event

        if settings.is_development or settings.is_production:
            sentry_sdk.init(
                dsn=settings.SENTRY_SDK_DSN,
                traces_sample_rate=1.0,
                profiles_sample_rate=1.0,
                server_name=settings.APP_NAME,
                before_send=before_send,
                integrations=[
                    CeleryIntegration(),
                    SqlalchemyIntegration(),
                    RedisIntegration(),
                ],
            )

    init_sentry()


async def create_media_entry(
    file_name: str, file_path: str, file_type: str = "DOCUMENT"
) -> Media:
    """Create a new media entry.

    Args:
        file_name: Name of the file
        file_path: Path where file will be stored
        file_content: Binary content of the file
        file_type: Type of media (default: DOCUMENT)

    Returns:
        Media: Created media entry
    """
    async with async_session() as session:
        async with session.begin():
            # TODO: Store file_content in your storage system (S3, etc.)
            # For now, we're just storing metadata
            media = Media(file_name=file_name, file_path=file_path, file_type=file_type)
            session.add(media)
            await session.flush()
            return media


async def create_document_intake_entry(
    email_body: str,
    media_id: Optional[str] = None,
    status: DocumentIntakeStatus = DocumentIntakeStatus.PENDING,
    error_message: Optional[str] = None,
    source: DocumentIntakeSource = DocumentIntakeSource.EMAIL,  # Default to EMAIL for backward compatibility
    intake_by: str = IntakeBy.SYSTEM,  # Default to SYSTEM for backward compatibility
) -> tuple[str, str]:
    """Create a new document intake entry.

    Args:
        email_body: Content of the email
        media_id: Optional ID of associated media entry
        status: Status of the intake (default: PENDING)
        error_message: Optional error message if status is FAILED
        source: Source of the intake (EMAIL/MANUAL)
        intake_by: Who initiated the intake (email/user email)

    Returns:
        tuple[str, str]: A tuple containing the request_id and the intake_id
    """
    async with async_session() as session:
        async with session.begin():
            request_id = str(ULID())
            doc_intake = DocumentIntakeHistory(
                status=status,
                source=source,
                email_body=email_body,
                media_id=media_id,
                doc_type_id="01K1AGGAEZAC16072DAMTBSXF2",
                request_id=request_id,
                error_message=(
                    error_message if status == DocumentIntakeStatus.FAILED else None
                ),
                intake_by=intake_by,
            )
            session.add(doc_intake)
            await session.flush()
            return request_id, doc_intake.id


@celery_app.task(name="core.utils.celery_worker.process_email_content")
def process_email_content(
    email_body: str,
    attachment_data: Optional[dict] = None,
    client_id: str | None = None,
    mail_date: datetime | None = None,
) -> dict:
    """Process email content and create necessary entries."""
    try:
        loop = get_or_create_event_loop()

        # If we have attachment data, create media entry first
        if attachment_data:
            print(
                f"[EMAIL PROCESSING] Processing attachment: {attachment_data['file_name']}"
            )

            # Generate unique filename
            unique_id = str(ULID())
            file_name = f"{unique_id}.pdf"

            # Create directory for storing files if it doesn't exist
            storage_dir = Path("/tmp/document_intake")
            storage_dir.mkdir(parents=True, exist_ok=True)

            # Save file locally
            file_path = storage_dir / file_name
            try:
                # Get file content from attachment_data
                file_content = attachment_data.get("file_content")
                if not file_content:
                    raise ValueError("No file content provided in attachment_data")

                # Save the file content
                print(f"[EMAIL PROCESSING] Saving file to: {file_path}")
                with open(file_path, "wb") as f:
                    f.write(file_content)

                print(f"[EMAIL PROCESSING] File saved successfully at: {file_path}")

                # Create media entry with file content
                media_entry = loop.run_until_complete(
                    create_media_entry(
                        file_name=file_name,
                        file_path=str(file_path),
                        file_type=MediaType.DOCUMENT,
                    )
                )
                print(
                    f"[EMAIL PROCESSING] Created media entry with ID: {media_entry.id}"
                )

                # Create document intake entry with media reference
                request_id, intake_id = loop.run_until_complete(
                    create_document_intake_entry(
                        email_body=email_body, media_id=media_entry.id
                    )
                )
                print(
                    f"[REQUEST: {request_id}] Created document intake entry with ID: {intake_id}"
                )

                # Process the document for extraction
                async def process_doc():
                    """Process the document for extraction"""
                    async with async_session() as session:
                        async with session.begin():
                            # Initialize services
                            doc_service = DocumentIntakeService(session=session)
                            audit_logger = AuditLogger(session=session)

                            try:
                                print(
                                    f"[REQUEST: {request_id}] Starting document processing"
                                )
                                # Create UploadFile object from the saved file
                                upload_file = UploadFile(
                                    filename=attachment_data["file_name"],
                                    file=open(file_path, "rb"),
                                    size=file_path.stat().st_size,
                                )

                                # Process document with CIOMS as default doc type
                                result = await doc_service.process_document(
                                    file=upload_file,
                                    doc_type="CIOMS",  # Taking static doc type for now, will be changed to dynamic doc type given by AI in future
                                    request_id=request_id,
                                    audit_logger=audit_logger,
                                    do_intake_entry=False,
                                    intake_id=intake_id,
                                )

                                # Log the extraction output
                                print(
                                    f"\n[REQUEST: {request_id}] Document Extraction Results:"
                                )
                                print("=" * 50)
                                print(f"Request ID: {result.request_id}")
                                print(f"Status: {result.status}")
                                if result.data:
                                    print("Extracted Data:")
                                    print(result.data)
                                if result.error_message:
                                    print(f"Error: {result.error_message}")
                                print("=" * 50)
                                print(
                                    f"[REQUEST: {request_id}] Document processing completed"
                                )

                                # Create case entry if extraction was successful and client_id is provided
                                case_id = None
                                if (
                                    result.status == "success"
                                    and result.data
                                    and client_id
                                ):
                                    try:
                                        # Create case using the class method
                                        case = await CaseService.create_case_from_extraction(
                                            session=session,
                                            extraction_data=result.data,
                                            client_id=client_id,
                                            request_id=request_id,
                                            mail_date=mail_date,
                                        )

                                        # Add case to session and flush
                                        session.add(case)
                                        await session.flush()
                                        case_id = case.id

                                        print(
                                            f"[REQUEST: {request_id}] Created case entry with ID: {case_id}"
                                        )
                                    except NoActiveConfigurationError as e:
                                        print(
                                            f"[REQUEST: {request_id}] Could not create case: {str(e)}"
                                        )
                                    except Exception as case_error:
                                        print(
                                            f"[REQUEST: {request_id}] Error creating case: {str(case_error)}"
                                        )
                                        print(str(traceback.format_exc()))

                                return result, case_id

                            except Exception as file_error:
                                print(
                                    f"[REQUEST: {request_id}] Error processing file: {str(file_error)}"
                                )
                                print(
                                    f"[REQUEST: {request_id}] File path attempted: {file_path}"
                                )
                                print(str(traceback.format_exc()))
                                raise
                            finally:
                                # Clean up the temporary file
                                try:
                                    if file_path.exists():
                                        file_path.unlink()
                                        print(
                                            f"[REQUEST: {request_id}] Cleaned up temporary file: {file_path}"
                                        )
                                except Exception as cleanup_error:
                                    print(
                                        f"[REQUEST: {request_id}] Error cleaning up temporary file: {cleanup_error}"
                                    )

                # Run document processing
                extraction_result, case_id = loop.run_until_complete(process_doc())

                return {
                    "request_id": request_id,
                    "intake_id": intake_id,
                    "media_id": media_entry.id,
                    "case_id": case_id,
                    "status": "success",
                    "extraction_status": extraction_result.status,
                    "extraction_data": extraction_result.data,
                    "timestamp": datetime.now(UTC).isoformat(),
                }

            except Exception as e:
                print(f"[EMAIL PROCESSING] Error in media/intake creation: {str(e)}")
                print(str(traceback.format_exc()))

                # Clean up the temporary file if it exists
                try:
                    if file_path.exists():
                        file_path.unlink()
                        print(
                            f"[EMAIL PROCESSING] Cleaned up temporary file after error: {file_path}"
                        )
                except Exception as cleanup_error:
                    print(
                        f"[EMAIL PROCESSING] Error cleaning up temporary file: {cleanup_error}"
                    )

                # Create document intake entry with failed status
                try:
                    request_id, intake_id = loop.run_until_complete(
                        create_document_intake_entry(
                            email_body=email_body,
                            media_id=None,
                            status=DocumentIntakeStatus.FAILED,
                            error_message=str(e),
                        )
                    )
                    print(
                        f"[REQUEST: {request_id}] Created failed intake entry with ID: {intake_id}"
                    )
                except Exception as inner_e:
                    print(
                        f"[EMAIL PROCESSING] Error creating failed intake entry: {str(inner_e)}"
                    )

                return {
                    "status": "error",
                    "error": str(e),
                    "intake_id": intake_id if "intake_id" in locals() else None,
                    "timestamp": datetime.now(UTC).isoformat(),
                }

        else:
            # Create document intake entry without media reference
            print("[EMAIL PROCESSING] Processing email without attachment")
            try:
                request_id, intake_id = loop.run_until_complete(
                    create_document_intake_entry(
                        email_body=email_body,
                        media_id=None,
                        status=DocumentIntakeStatus.FAILED,
                        error_message=NO_ATTACHMENT_FOUND_IN_EMAIL,
                    )
                )
                print(
                    f"[REQUEST: {request_id}] Created intake entry without attachment, ID: {intake_id}"
                )

                return {
                    "request_id": request_id,
                    "intake_id": intake_id,
                    "media_id": None,
                    "status": "success",
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            except Exception as e:
                print(f"[EMAIL PROCESSING] Error in intake creation: {str(e)}")
                print(str(traceback.format_exc()))

                # Create document intake entry with failed status
                try:
                    request_id, intake_id = loop.run_until_complete(
                        create_document_intake_entry(
                            email_body=email_body,
                            media_id=None,
                            status=DocumentIntakeStatus.FAILED,
                            error_message=str(e),
                        )
                    )
                    print(
                        f"[REQUEST: {request_id}] Created failed intake entry with ID: {intake_id}"
                    )
                except Exception as inner_e:
                    print(
                        f"[EMAIL PROCESSING] Error creating failed intake entry: {str(inner_e)}"
                    )

                return {
                    "status": "error",
                    "error": str(e),
                    "intake_id": intake_id if "intake_id" in locals() else None,
                    "timestamp": datetime.now(UTC).isoformat(),
                }

    except Exception as e:
        print(f"[EMAIL PROCESSING] Error processing email content: {str(e)}")
        print(str(traceback.format_exc()))
        return {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now(UTC).isoformat(),
        }


@celery_app.task(bind=True, ignore_result=True)
def pooling_mail_box(
    self,
    mail_box_config_id,
    frequency: FrequencyType | None = None,
    additional_filter: str | None = None,
):
    """Pooling mail box"""

    from apps.mail_box_config.helper import revoke_running_task

    try:
        print(f"CurrentDatetime: {datetime.now()}")
        print(f"Frequency: {frequency}")
        print(f"mail_box_config_id: {mail_box_config_id}")

        loop = get_or_create_event_loop()
        mail_box_config = loop.run_until_complete(
            fetch_mail_box_config(mail_box_config_id)
        )

        if not mail_box_config:
            loop = get_or_create_event_loop()
            loop.run_until_complete(revoke_running_task(mail_box_config_id))
            return

        if mail_box_config.is_active is False:
            loop = get_or_create_event_loop()
            loop.run_until_complete(revoke_running_task(mail_box_config_id))
            return

        provider = mail_box_config.provider
        password = mail_box_config.app_password
        email = mail_box_config.recipient_email

        print(f"MailBox: {email}")

        last_execution_date = mail_box_config.last_execution
        if last_execution_date is None:
            last_execution_date = mail_box_config.created_at

        if provider == Providers.MICROSOFT:
            loop = get_or_create_event_loop()
            (client_id, redirect_uri, client_secret, refresh_token_validity_days) = (
                loop.run_until_complete(fetch_outlook_settings())
            )
            list_of_items = fetch_email_outlook(
                microsoft_client_id=client_id,
                client_secret=client_secret,
                password=password,
                last_execution_date=last_execution_date,
                app_password_expiry=mail_box_config.app_password_expired_at,
            )

            # Log the fetched emails details
            print("\n" + "=" * 50)
            print(f"Email Fetch Summary at {datetime.now()}")
            print("=" * 50)
            print(f"Last Execution Date: {last_execution_date}")
            print(f"Total Emails Fetched: {len(list_of_items)}")
            print("=" * 50 + "\n")

            # Process each email
            for idx, email in enumerate(list_of_items, 1):
                print(f"\nEmail #{idx}:")
                print("-" * 30)
                print(f"ID: {email['id']}")
                print(f"From: {email['from']}")
                print(f"Subject: {email['subject']}")
                print(f"Received Date: {email['date']}")

                # Handle attachments by creating separate tasks
                if email["attachment"]:
                    num_attachments = len(email["attachment"])
                    print(
                        f"\nCreating {num_attachments} processing tasks for email attachments..."
                    )

                    for idx, fname in enumerate(email["filename"]):
                        print(
                            f"\nScheduling task for attachment {idx + 1} of {num_attachments}: {fname}"
                        )

                        # Get attachment size from the metadata
                        file_size = email["attachment"][idx].get("size", None)
                        if file_size:
                            print(f"Attachment size: {file_size} bytes")

                        # Create a new task for processing this attachment
                        attachment_data = {
                            "file_name": fname,
                            "file_path": fname,
                            "file_size": file_size,
                            "file_content": email["attachment"][idx].get(
                                "content", None
                            ),
                        }

                        # Process email content in a separate task
                        task_result = process_email_content.apply_async(
                            kwargs={
                                "email_body": email.get("body", ""),
                                "attachment_data": attachment_data,
                                "client_id": mail_box_config.client_id,
                                "mail_date": email.get("date", None),
                            }
                        )
                        print(f"Created processing task with ID: {task_result.id}")

                else:
                    print("\nNo attachments found. Creating single processing task...")
                    # Create a task for processing email without attachment
                    task_result = process_email_content.apply_async(
                        kwargs={
                            "email_body": email.get("body", ""),
                            "client_id": mail_box_config.client_id,
                            "mail_date": email.get("date", None),
                        }
                    )
                    print(f"Created processing task with ID: {task_result.id}")

                # Print preview of email body
                body_preview = email.get("body", "")[:200]  # First 200 characters
                if body_preview:
                    print("\nBody Preview:")
                    print(f"{body_preview}...")
                else:
                    print("\nBody: Empty")

                print("-" * 30)

            # Update last execution date to current time if emails were checked
            current_time = datetime.now(UTC).replace(tzinfo=None)
            asyncio.get_event_loop().run_until_complete(
                update_last_execution_date(mail_box_config_id, current_time)
            )

            # Schedule next execution based on frequency
            task_id = str(ULID())
            loop = get_or_create_event_loop()
            loop.run_until_complete(
                redis.set(name=str(mail_box_config_id), value=task_id)
            )

            if frequency:
                match frequency:
                    case FrequencyType.DAILY:
                        days = 1
                        eta = datetime.now(UTC).replace(tzinfo=None) + timedelta(
                            days=days
                        )
                    case FrequencyType.WEEKLY:
                        days = 7
                        eta = datetime.now(UTC).replace(tzinfo=None) + timedelta(
                            days=days
                        )
                    case FrequencyType.MONTHLY:
                        days = 30
                        eta = datetime.now(UTC).replace(tzinfo=None) + timedelta(
                            days=days
                        )
                    case FrequencyType.SECONDLY30:
                        seconds = 30
                        eta = datetime.now(UTC).replace(tzinfo=None) + timedelta(
                            seconds=seconds
                        )
                    case FrequencyType.SECONDLY60:
                        seconds = 60
                        eta = datetime.now(UTC).replace(tzinfo=None) + timedelta(
                            seconds=seconds
                        )
                    case _:
                        seconds = 30
                        eta = datetime.now(UTC).replace(tzinfo=None) + timedelta(
                            seconds=seconds
                        )

                print(f"Scheduling next execution at: {eta}")
                self.apply_async(
                    eta=eta,
                    task_id=task_id,
                    args=[mail_box_config_id, frequency, additional_filter],
                )

    except Exception as e:
        capture_exception(e)
        print(str(traceback.format_exc()))

        # Even if there's an error, try to schedule the next run
        if frequency:
            try:
                task_id = str(ULID())
                eta = datetime.now(UTC).replace(tzinfo=None) + timedelta(
                    seconds=30
                )  # Default to 30 seconds on error
                print(f"Scheduling next execution after error at: {eta}")
                self.apply_async(
                    eta=eta,
                    task_id=task_id,
                    args=[mail_box_config_id, frequency, additional_filter],
                )
            except Exception as schedule_error:
                print(f"Error scheduling next execution: {str(schedule_error)}")


@celery_app.task(
    bind=True, max_retries=3, name="core.utils.celery_worker.process_case_intake_file"
)
def process_case_intake_file(
    self,
    file_path: str,
    original_filename: str,
    processing_method: CaseProcessingMethod,
    user_email: str,
    client_id: str,
) -> None:
    """Process a single case intake file."""
    print(f"Starting to process file: {original_filename}")
    print(f"Task ID: {self.request.id}")
    print(f"Processing method: {processing_method}")
    print(f"File path: {file_path}")

    try:
        loop = get_or_create_event_loop()
        print("Created event loop")

        # 1. Create media entry
        media_entry = loop.run_until_complete(
            create_media_entry(
                file_name=original_filename,
                file_path=file_path,
                file_type=MediaType.DOCUMENT,
            )
        )
        print(f"Created media entry with ID: {media_entry.id}")

        # 2. Create document intake entry with MANUAL source and user email
        request_id, intake_id = loop.run_until_complete(
            create_document_intake_entry(
                email_body="",  # No email body for PDF files
                media_id=media_entry.id,
                status=DocumentIntakeStatus.IN_PROGRESS,
                source=DocumentIntakeSource.MANUAL,  # Set source as MANUAL for API uploads
                intake_by=user_email,  # Use the user's email
            )
        )
        print(f"Created intake entry with ID: {intake_id}")

        try:
            # 3. Process document using AI
            async def process_doc():
                """
                Process document using AI
                """
                async with async_session() as session:
                    async with session.begin():
                        doc_service = DocumentIntakeService(session=session)
                        audit_logger = AuditLogger(session=session)

                        # Create UploadFile object from the saved file
                        upload_file = UploadFile(
                            filename=original_filename,
                            file=open(file_path, "rb"),
                            size=Path(file_path).stat().st_size,
                        )

                        # Process document
                        result = await doc_service.process_document(
                            file=upload_file,
                            doc_type=DocumentType.CIOMS,  # Use CIOMS type for PDF files
                            request_id=request_id,
                            audit_logger=audit_logger,
                            do_intake_entry=False,
                            intake_id=intake_id,
                        )

                        # 4. Create case from extraction if successful
                        if result.status == "success" and result.data:
                            try:
                                # Use current datetime for manual case creation
                                # Remove timezone info to match database expectations
                                current_time = datetime.now(UTC).replace(tzinfo=None)
                                case = await CaseService.create_case_from_extraction(
                                    session=session,
                                    extraction_data=result.data,
                                    request_id=request_id,
                                    client_id=client_id,
                                    mail_date=current_time,  # Pass timezone-naive datetime
                                )
                                session.add(case)
                                print(
                                    f"Created case with current datetime: {current_time}"
                                )

                                # Update intake history status to COMPLETED only after successful case creation
                                intake_history = await session.get(
                                    DocumentIntakeHistory, intake_id
                                )
                                if intake_history:
                                    intake_history.status = (
                                        DocumentIntakeStatus.COMPLETED
                                    )
                                    intake_history.meta_data = {
                                        **(intake_history.meta_data or {}),
                                        "processing_method": processing_method,
                                        "original_filename": original_filename,
                                        "case_id": case.id,  # Store the created case ID
                                    }

                            except Exception as case_error:
                                # Update intake history status for case creation failure
                                intake_history = await session.get(
                                    DocumentIntakeHistory, intake_id
                                )
                                if intake_history:
                                    intake_history.status = DocumentIntakeStatus.FAILED
                                    intake_history.error_message = (
                                        f"Case creation failed: {str(case_error)}"
                                    )
                                    intake_history.meta_data = {
                                        **(intake_history.meta_data or {}),
                                        "processing_method": processing_method,
                                        "original_filename": original_filename,
                                        "error_type": "case_creation_error",
                                    }
                                raise case_error
                        else:
                            # AI extraction failed
                            intake_history = await session.get(
                                DocumentIntakeHistory, intake_id
                            )
                            if intake_history:
                                intake_history.status = DocumentIntakeStatus.FAILED
                                intake_history.error_message = (
                                    result.error_message or "AI extraction failed"
                                )
                                intake_history.meta_data = {
                                    **(intake_history.meta_data or {}),
                                    "processing_method": processing_method,
                                    "original_filename": original_filename,
                                    "error_type": "extraction_error",
                                }
                        return result

            # Run the async processing in the event loop
            result = loop.run_until_complete(process_doc())
            print(f"Document processing completed with status: {result.status}")

        except Exception as process_error:
            # Update intake history status on failure
            async def update_failure_status(error_msg: str):
                """Update intake history status on failure"""
                async with async_session() as session:
                    async with session.begin():
                        intake_history = await session.get(
                            DocumentIntakeHistory, intake_id
                        )
                        if intake_history:
                            intake_history.status = DocumentIntakeStatus.FAILED
                            intake_history.error_message = error_msg
                            intake_history.meta_data = {
                                **(intake_history.meta_data or {}),
                                "processing_method": processing_method,
                                "original_filename": original_filename,
                                "error_type": "processing_error",
                            }

            loop.run_until_complete(update_failure_status(str(process_error)))
            raise  # Re-raise the original exception

    except Exception as task_error:
        print(f"Error processing file {original_filename}: {task_error}")
        print(str(traceback.format_exc()))
        # Retry the task up to 3 times
        self.retry(exc=task_error, countdown=60)  # Retry after 1 minute
    finally:
        # Clean up the temporary file
        try:
            if Path(file_path).exists():
                Path(file_path).unlink()
                print(f"Cleaned up temporary file: {file_path}")
        except Exception as cleanup_error:
            print(f"Error cleaning up temporary file: {cleanup_error}")


@celery_app.task
async def cleanup_intake_files(file_paths: list[str]) -> None:
    """Clean up temporary intake files after processing.

    Args:
        file_paths: List of file paths to clean up
    """
    for file_path in file_paths:
        try:
            if Path(file_path).exists():
                Path(file_path).unlink()
                print(f"Cleaned up file: {file_path}")
        except Exception as e:
            print(f"Error cleaning up file {file_path}: {str(e)}")
