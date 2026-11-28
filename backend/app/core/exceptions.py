class IngestionError(Exception):
    """Base exception for document ingestion layer."""
    def __init__(self, message: str, retryable: bool = False, details: dict = None):
        super().__init__(message)
        self.message = message
        self.retryable = retryable
        self.details = details or {}


class FileValidationError(IngestionError):
    """Raised when file validation fails (size, format, extension)."""
    pass


class CorruptedFileError(IngestionError):
    """Raised when file contents cannot be parsed or are corrupt."""
    pass


class UnsupportedFormatError(IngestionError):
    """Raised when document format is not supported."""
    pass


class FileSizeLimitError(FileValidationError):
    """Raised when file exceeds size limit."""
    pass


class ParserError(IngestionError):
    """Raised during document parsing failure."""
    pass


class DocumentDuplicateError(IngestionError):
    """Raised when an exact duplicate document is detected and not updated."""
    pass
