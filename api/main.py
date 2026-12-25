"""FastAPI application entrypoint for FinPilot AI."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from agents.graph import setup_checkpointer_tables
from api.auth.security import validate_jwt_secret_on_startup
from api.errors import APIError
from api.routes import admin, ask, auth, findings, imports, records, system, uploads
from api.settings import get_settings


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan hook (validates JWT_SECRET, ensures uploads dir & checkpoint tables)."""
    settings = get_settings()
    validate_jwt_secret_on_startup(settings)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    setup_checkpointer_tables(settings.database_url)
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title="FinPilot AI API",
        version="0.2.0",
        description=(
            "Deterministic GST compliance and bill reconciliation API. "
            "Uploaded bills are sent to the Gemini API for structured field extraction."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def add_security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        return response

    @application.exception_handler(APIError)
    async def handle_api_error(_request: Request, exc: APIError) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message)

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return _error_response(exc.status_code, f"http_{exc.status_code}", str(exc.detail))

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        )
        return _error_response(422, "validation_error", details)

    @application.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request, exc: Exception
    ) -> JSONResponse:
        return _error_response(
            500, "internal_error", f"Unexpected server error ({type(exc).__name__})."
        )

    application.include_router(system.router)
    application.include_router(auth.router)
    application.include_router(admin.router)
    application.include_router(records.router)
    application.include_router(findings.router)
    application.include_router(uploads.router)
    application.include_router(imports.router)
    application.include_router(ask.router)
    return application


app = create_app()
