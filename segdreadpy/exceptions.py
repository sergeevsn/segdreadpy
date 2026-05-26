class SegDError(Exception):
    """Base error raised by segdreadpy."""


class SegDFormatError(SegDError):
    """Raised when input bytes do not look like a supported SEG-D record."""


class UnsupportedFormatError(SegDError):
    """Raised for recognized SEG-D variants that are not implemented yet."""
