"""Uniform error responses.

FR-019: every user-triggerable failure returns a readable message identifying what
went wrong. One shape for all of them means the client renders failures from a
single component instead of guessing at each endpoint's error format.

No raw exception text or stack trace ever reaches the browser.
"""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ...core.logging import get_logger, log_failure

logger = get_logger("api.errors")


class ApiError(Exception):
    """Raised by endpoints; rendered into the standard error envelope."""

    def __init__(self, code: str, message: str, status_code: int, detail: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.detail = detail


def _body(code: str, message: str, detail: str | None = None) -> dict:
    payload: dict[str, object] = {"code": code, "message": message}
    if detail:
        payload["detail"] = detail
    return {"error": payload}


# ------------------------------------------------------- common failures
def unsupported_media_type(detail: str | None = None) -> ApiError:
    return ApiError(
        "unsupported_media_type",
        "That file type is not supported. Upload a JPEG, PNG, BMP, or TIFF image.",
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail,
    )


def file_too_large(limit_bytes: int, detail: str | None = None) -> ApiError:
    return ApiError(
        "file_too_large",
        f"Image exceeds the {limit_bytes // (1024 * 1024)} MB limit.",
        status.HTTP_413_CONTENT_TOO_LARGE,
        detail,
    )


def undecodable_image(detail: str | None = None) -> ApiError:
    return ApiError(
        "undecodable_image",
        "That file could not be read as an image. It may be corrupt or incomplete.",
        status.HTTP_400_BAD_REQUEST,
        detail,
    )


def not_found(what: str) -> ApiError:
    return ApiError("not_found", f"{what} was not found.", status.HTTP_404_NOT_FOUND)


def model_unavailable(detail: str | None = None) -> ApiError:
    return ApiError(
        "model_unavailable",
        "The classification model is unavailable. Check the service logs.",
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail,
    )


def storage_unavailable(detail: str | None = None) -> ApiError:
    return ApiError(
        "storage_unavailable",
        "Image storage is unreachable. Confirm MinIO is running.",
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail,
    )


def database_unavailable(detail: str | None = None) -> ApiError:
    return ApiError(
        "database_unavailable",
        "The database is unreachable. Confirm the MySQL80 service is running.",
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail,
    )


def validation_error(message: str, detail: str | None = None) -> ApiError:
    return ApiError("validation_error", message, status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


# --------------------------------------------------------------- handlers
def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(exc.code, exc.message, exc.detail),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_body(
                "validation_error",
                "The request could not be processed.",
                f"{field}: {first.get('msg', 'invalid value')}" if field else None,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "http_error"
        return JSONResponse(
            status_code=exc.status_code,
            content=_body(code, str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Log the detail; return a generic message. Raw exception text must not
        # reach the browser.
        log_failure(
            logger,
            operation=f"{request.method} {request.url.path}",
            failure_category="unhandled_exception",
            detail=str(exc),
            exc_info=True,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_body("internal_error", "Something went wrong on the server."),
        )
