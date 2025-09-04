"""Case intake service module."""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from ulid import ULID

from apps.case.constants.messages import PROCESSING_STARTED
from apps.case.types.common_types import CaseProcessingMethod
from constants.config import ALLOWED_ATTACHMENT_EXTENSIONS
from core.db import db_session
from core.utils import logger
from core.utils.celery_worker import process_case_intake_file
from core.utils.schema import SuccessResponse


class CaseIntakeService:
    """Service for handling case intake processing."""

    def __init__(self, session: Annotated[AsyncSession, Depends(db_session)]):
        """Initialize the service.

        Args:
            session: Database session
        """
        self.session = session

    async def process_case_intake(
        self,
        processing_method: CaseProcessingMethod,
        files: list[UploadFile],
        user_email: str,
        client_id: str,
    ) -> SuccessResponse:
        """Process case intake files.

        Args:
            processing_method: Method to process the cases (automatic/manual)
            files: List of PDF files to process

        Returns:
            SuccessResponse with processing started message
        """
        # Validate file types
        for file in files:
            ext = Path(file.filename).suffix.split(".")[-1].lower()
            if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
                raise HTTPException(
                    status_code=400,
                    detail=f"File {file.filename} is not a PDF file. Only PDF files are allowed.",
                )

        # Generate unique filename and save files
        storage_dir = Path("/tmp/document_intake")
        storage_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Process each file
            for file in files:
                try:
                    # Read file content
                    content = await file.read()

                    # Generate unique filename
                    unique_id = str(ULID())
                    original_filename = file.filename
                    ext = Path(original_filename).suffix
                    temp_filename = f"{unique_id}{ext}"
                    file_path = storage_dir / temp_filename

                    # Save file locally
                    logger.info(f"Saving file to: {str(file_path)}")
                    with open(file_path, "wb") as f:
                        f.write(content)
                    await file.seek(0)  # Reset file pointer for potential reuse

                    logger.info(f"File saved successfully at: {str(file_path)}")

                    # Create celery task for processing
                    task = process_case_intake_file.apply_async(
                        kwargs={
                            "file_path": str(file_path),
                            "original_filename": original_filename,
                            "processing_method": processing_method,
                            "user_email": user_email,
                            "client_id": client_id,
                        }
                    )
                    logger.info(f"Created task with ID: {task.id}")

                except Exception as e:
                    logger.error(f"Error processing file {file.filename}: {str(e)}")
                    # Clean up on error
                    if file_path.exists():
                        file_path.unlink()
                    raise HTTPException(
                        status_code=500,
                        detail=f"Failed to process file {file.filename}: {str(e)}",
                    )

            return SuccessResponse(message=PROCESSING_STARTED)

        except Exception as e:
            # Clean up any saved files on error
            for temp_file in storage_dir.glob("*"):
                try:
                    temp_file.unlink()
                except Exception:
                    pass
            raise HTTPException(
                status_code=500, detail=f"Failed to process files: {str(e)}"
            )
