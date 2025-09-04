"""Case intake service module."""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from apps.case.constants.messages import PROCESSING_STARTED
from apps.case.types.common_types import CaseProcessingMethod
from constants.config import ALLOWED_ATTACHMENT_EXTENSIONS
from core.common_helpers import upload_file_to_s3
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

        try:
            # Process each file
            for file in files:
                try:
                    # Upload file to S3 and get the key for media table
                    s3_key = upload_file_to_s3(client_id, file)
                    logger.info(f"File uploaded to S3 with key: {s3_key}")

                    # Create celery task for processing
                    task = process_case_intake_file.apply_async(
                        kwargs={
                            "s3_key": str(s3_key),  # Pass S3 key for media table
                            "original_filename": file.filename,
                            "processing_method": processing_method,
                            "user_email": user_email,
                            "client_id": client_id,
                        }
                    )
                    logger.info(f"Created task with ID: {task.id}")

                except Exception as e:
                    logger.error(f"Error processing file {file.filename}: {str(e)}")
                    raise HTTPException(
                        status_code=500,
                        detail=f"Failed to process file {file.filename}: {str(e)}",
                    )

            return SuccessResponse(message=PROCESSING_STARTED)

        except Exception as e:
            raise HTTPException(
                status_code=500, detail=f"Failed to process files: {str(e)}"
            )
