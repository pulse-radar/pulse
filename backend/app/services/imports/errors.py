"""Import-specific error carrying a stable code and a user-facing message."""

from app.core.exceptions import PulseError


class ImportError_(PulseError):  # trailing underscore: avoid shadowing builtin ImportError
    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(code=code, message=message, status_code=status_code)
