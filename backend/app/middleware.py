"""
middleware.py - HTTP Request-ID, timing, logging, and payload-limit middleware (T3.2).
"""

import time
import uuid
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response, JSONResponse

from app.logging_config import request_id_ctx
from app.errors import format_error_response

logger = logging.getLogger("app.access")

MAX_BODY_SIZE_BYTES = 16 * 1024  # 16 KB limit per Master Plan §18.7


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        # 1. Enforce payload size limit on requests with content-length
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_SIZE_BYTES:
            req_id = str(uuid.uuid4())
            return JSONResponse(
                status_code=413,
                content=format_error_response(
                    "payload_too_large",
                    f"Request payload exceeds maximum allowed size of {MAX_BODY_SIZE_BYTES} bytes.",
                    req_id
                )
            )

        # 2. Extract or generate Request ID
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)

        start_time = time.perf_counter()
        try:
            response = await call_next(request)
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            response.headers["X-Request-ID"] = req_id

            logger.info(
                f"{request.method} {request.url.path} - {response.status_code} ({duration_ms:.1f}ms)"
            )
            return response
        except Exception:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            logger.error(
                f"{request.method} {request.url.path} - EXCEPTION ({duration_ms:.1f}ms)"
            )
            raise
        finally:
            request_id_ctx.reset(token)
