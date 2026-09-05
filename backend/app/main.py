from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.analysis import router as analysis_router
from app.api.claims import router as claims_router
from app.api.evidence import router as evidence_router
from app.config import get_settings
from app.db import init_db
from app.errors import AppError
from app.logging_config import configure_logging, get_logger

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("startup app_env=%s database_url=%s", settings.app_env, settings.database_url)
    yield


app = FastAPI(
    title="Return Evidence Integrity Engine",
    version="0.1.0-phase1",
    description=(
        "Phase 1 (Minimum MVP): a single real baseline evidence-quality signal. "
        "This API does NOT yet implement AI-manipulation detection, evidence "
        "reuse detection, SKU-consistency checking, or claim-consistency "
        "checking -- see ARCHITECTURE.md for the full planned design."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    logger.warning("app_error path=%s code=%s message=%s", request.url.path, exc.code, exc.message)
    return JSONResponse(
        status_code=exc.http_status,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.exception_handler(Exception)
def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_error path=%s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "An unexpected error occurred."}},
    )


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


app.include_router(claims_router)
app.include_router(evidence_router)
app.include_router(analysis_router)
