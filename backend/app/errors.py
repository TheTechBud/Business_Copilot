"""
errors.py - Error shapes and exception handlers for uniform API responses (T3.2).
"""

from typing import Any, List, Optional
from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import logging

from app.logging_config import request_id_ctx

logger = logging.getLogger("app.errors")


class AppError(Exception):
    """Base application exception."""
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Optional[List[Any]] = None
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class NotFoundError(AppError):
    def __init__(self, message: str, details: Optional[List[Any]] = None):
        super().__init__(
            code="not_found",
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            details=details
        )


class BadRequestError(AppError):
    def __init__(self, message: str, details: Optional[List[Any]] = None):
        super().__init__(
            code="bad_request",
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details
        )


class DatabaseUnavailableError(AppError):
    def __init__(self, message: str = "Database is currently unreachable.", details: Optional[List[Any]] = None):
        super().__init__(
            code="database_unavailable",
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details
        )


class QueryTimeoutError(AppError):
    def __init__(self, message: str = "Query exceeded statement timeout.", details: Optional[List[Any]] = None):
        super().__init__(
            code="query_timeout",
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details
        )


def format_error_response(code: str, message: str, request_id: str, details: Optional[List[Any]] = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
            "details": details or []
        }
    }


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    req_id = request_id_ctx.get() or request.headers.get("X-Request-ID", "unknown")
    return JSONResponse(
        status_code=exc.status_code,
        content=format_error_response(exc.code, exc.message, req_id, exc.details)
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    req_id = request_id_ctx.get() or request.headers.get("X-Request-ID", "unknown")
    formatted_details = []
    for err in exc.errors():
        loc = " -> ".join(str(part) for part in err.get("loc", []))
        formatted_details.append({
            "field": loc,
            "issue": err.get("msg", "Invalid value"),
            "type": err.get("type", "value_error")
        })
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=format_error_response(
            "validation_error",
            "Request parameter validation failed.",
            req_id,
            formatted_details
        )
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    req_id = request_id_ctx.get() or request.headers.get("X-Request-ID", "unknown")
    logger.exception(f"Unhandled server error on {request.method} {request.url.path} [req:{req_id}]")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=format_error_response(
            "internal_error",
            "An unexpected server error occurred. Please refer to request_id for support.",
            req_id
        )
    )
