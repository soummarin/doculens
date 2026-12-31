"""FastAPI application."""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.api.routes import documents, exports, meta, reporting, review, settings
from app.core.config import Settings, get_settings
from app.core.database import get_engine
from app.core.errors import error_body, register_error_handlers
from app.core.logging import configure_logging

logger = logging.getLogger("doculens.api")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
API_DOCS = Path(__file__).parent / "static" / "api-docs"
CONTENT_POLICY = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
)


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    # SQLite folds its journal into the database file when the last connection closes.
    get_engine().dispose()


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or get_settings()
    configure_logging(config.log_level)
    config.ensure_directories()
    app = FastAPI(
        title="DocuLens API",
        version=__version__,
        description="Local document intelligence: upload, extract, review and export. Everything stays on this computer.",
        # FastAPI's own page loads its scripts from a public server. DocuLens serves them itself, below.
        docs_url=None,
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=_lifespan,
    )
    register_error_handlers(app)

    own_origins = {f"http://{host}:{config.port}" for host in ("localhost", "127.0.0.1")}
    trusted_origins = own_origins | set(config.cors_origins)
    hard_limit = (config.hard_max_upload_mb + 5) * 1024 * 1024 * 4

    @app.middleware("http")
    async def guard_and_log(request: Request, call_next):
        started = time.monotonic()
        request_id = uuid.uuid4().hex[:12]
        # DocuLens has no accounts, so another website open in the same browser must not be
        # able to post to it. Browsers always send Origin on such requests.
        origin = request.headers.get("origin")
        length = request.headers.get("content-length", "0")
        if request.method not in SAFE_METHODS and origin and origin not in trusted_origins:
            response = JSONResponse(error_body("forbidden_origin", "Requests from this website are not allowed."), 403)
        elif "transfer-encoding" in request.headers and "content-length" not in request.headers:
            # Without a stated length the limit below could not be applied before the body is stored.
            response = JSONResponse(error_body("length_required", "The request must state its length."), 411)
        elif length.isdigit() and int(length) > hard_limit:
            response = JSONResponse(
                error_body("too_large", "The upload is too large. Send fewer files at a time."), 413
            )
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        # Another website cannot even show a page picture whose address it has guessed.
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", CONTENT_POLICY)
        if request.url.path.startswith("/api/"):
            # Paths hold only identifiers. Query strings can hold search words, so they stay out.
            logger.info(
                "request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round((time.monotonic() - started) * 1000),
                },
            )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
        expose_headers=["Content-Disposition"],
    )
    # Rejecting unknown Host headers stops DNS rebinding from reaching a local server.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.allowed_hosts)

    api = APIRouter(prefix="/api/v1")
    for module in (meta, documents, review, reporting, exports, settings):
        api.include_router(module.router)
    app.include_router(api)

    @app.get("/api/docs", include_in_schema=False)
    def api_reference() -> RedirectResponse:
        return RedirectResponse("/api/docs/")

    app.mount("/api/docs/", StaticFiles(directory=API_DOCS, html=True), name="api-docs")

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def unknown_endpoint(path: str) -> JSONResponse:
        return JSONResponse(error_body("not_found", "This endpoint does not exist."), 404)

    _serve_interface(app, config.frontend_dist)
    return app


def _serve_interface(app: FastAPI, dist: Path) -> None:
    """Serve the built interface when it exists, so one address is enough outside development."""
    if not (dist / "index.html").is_file():
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    public = {path.name for path in dist.iterdir() if path.is_file()}

    @app.get("/{path:path}", include_in_schema=False)
    def interface(path: str) -> FileResponse:
        name = path if path in public else "index.html"
        return FileResponse(dist / name, headers={"Cache-Control": "no-cache"})


app = create_app()
