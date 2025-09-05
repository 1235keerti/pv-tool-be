"""Constants for error messages in the case module."""

# Configuration related messages
DUPLICATE_CONFIG_NAME = "A configuration with this name already exists"
DUPLICATE_CONFIG_COMPONENTS = "A configuration with the same components already exists"
CONFIG_NOT_FOUND = "Configuration not found"
NO_ACTIVE_CONFIG = "No active case number configuration found"

# Component validation messages
DUPLICATE_ORDERING = "Duplicate ordering number found in configuration components"
INVALID_ORDERING_SEQUENCE = (
    "Component ordering must form a continuous sequence starting from 1"
)
MULTIPLE_SEQUENCE_TYPES = "Configuration can only use one type of sequence: SEQUENCE_MONTH, SEQUENCE_YEAR, or SEQUENCE_RUNNING"

# Case related messages
CASE_NOT_FOUND = "Case not found"
DUPLICATE_CASE_NUMBER = "Case number already exists"
MAX_PROMPT_LENGTH = 50
MAX_SEPARATOR_LENGTH = 10
LOOKUP_VALUE_NOT_FOUND = "Lookup value not found"
CASE_DETAILS_UPDATED_SUCCESSFULLY = "Case details updated successfully"
INVALID_ULID_FORMAT = "Invalid ULID format"
DUPLICATE_SOURCE_ID = "Duplicate source_id found in AER sources"
INVALID_DATE_FILTER = "Invalid date filter"
PROCESSING_STARTED = "Document processing started"
FILE_UPLOAD_ERROR = "Error in file upload."
FILE_DOWNLOAD_ERROR = "Error in file download."
