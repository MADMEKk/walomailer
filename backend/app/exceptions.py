class AppError(Exception):
    """Base application exception with HTTP status code."""

    status_code: int = 400
    code: str = "app_error"

    def __init__(self, message: str, status_code: int | None = None, code: str | None = None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_error"


class AuthorizationError(AppError):
    status_code = 403
    code = "authorization_error"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class GmailAPIError(AppError):
    status_code = 502
    code = "gmail_api_error"


class QuotaExceededError(AppError):
    status_code = 429
    code = "quota_exceeded"


class AccountDisconnectedError(AppError):
    status_code = 409
    code = "account_disconnected"


class DuplicateJobError(AppError):
    status_code = 409
    code = "duplicate_job"


class WebhookDeliveryError(AppError):
    status_code = 502
    code = "webhook_delivery_error"
