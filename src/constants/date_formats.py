# Common date format constants for reuse across the application

# ISO format with timezone
ISO_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# ISO format without timezone
ISO_DATETIME_NO_TZ = "%Y-%m-%dT%H:%M:%S"

# Date only formats
DATE_ONLY = "%Y-%m-%d"
DATE_ONLY_SLASH = "%Y/%m/%d"
DATE_ONLY_DOT = "%Y.%m.%d"
DATE_ONLY_DASH = "%d-%m-%Y"

# Time only formats
TIME_ONLY = "%H:%M:%S"
TIME_ONLY_NO_SECONDS = "%H:%M"

# Combined date and time formats
DATETIME_FILENAME = "%Y%m%d_%H%M%S"  # Used for file naming (e.g., 20241201_143022)
DATETIME_READABLE = "%d-%m-%Y"  # DD-MM-YYYY
DATETIME_READABLE_NO_SECONDS = "%Y-%m-%d %H:%M"

# Short formats
SHORT_DATE = "%m/%d/%Y"
SHORT_DATETIME = "%m/%d/%Y %H:%M"

# Database friendly formats
DB_DATETIME = "%Y-%m-%d %H:%M:%S"
DB_DATE = "%Y-%m-%d"

# Display formats
DISPLAY_DATE = "%B %d, %Y"  # January 01, 2024
DISPLAY_DATETIME = "%B %d, %Y at %I:%M %p"  # January 01, 2024 at 02:30 PM
