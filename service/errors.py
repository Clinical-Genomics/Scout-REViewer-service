"""Errors that are returned to the client as a message, rather than a bare server error.

The endpoints answer these with their status code and a JSON body `{"detail": message}`,
like FastAPI's own errors.
"""


class ServiceError(Exception):
    """A request failed because of the service setup, e.g. a missing default reference."""

    status_code = 500

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InputError(ServiceError):
    """A request failed because of its input, e.g. a missing file or a failed download."""

    status_code = 422


class ToolError(ServiceError):
    """REViewer or trgt failed. The message includes the end of the tool's error output."""

    status_code = 500
