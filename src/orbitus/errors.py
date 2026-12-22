"""The API error type (re-exported by ``orbitus.server``).

In its own module so that feature modules (``orbitus.features.*``) can raise it
without importing the HTTP server; worker processes import feature modules too.
"""

from __future__ import annotations


class ApiError(Exception):
    """An answer ``{"error": {code, message, detail}}`` with HTTP ``status``."""

    def __init__(self, status, code, message, detail=""):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail
