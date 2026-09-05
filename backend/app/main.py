from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.analysis import router as analysis_router
from app.api.catalog import router as catalog_router
from app.api.claims import router as claims_router
from app.api.evidence import router as evidence_router
from app.api.risk_assessment import router as risk_assessment_router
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
    version="0.6.0-phase2e-b",
    description=(
        "Phase 2E-B: five real, independently-explainable evidence-integrity signals "
        "(baseline quality, evidence reuse, product/SKU consistency, claim/evidence "
        "consistency, digital evidence integrity), now combined by a transparent, "
        "deterministic risk aggregator into an Evidence Integrity Score, a LOW/MEDIUM/HIGH "
        "risk tier, and a recommended action -- never a fraud determination. See "
        "ARCHITECTURE.md and app/aggregation/ for the full design; the ₹ financial "
        "(expected-loss/savings) model is not yet built -- see TODO.md."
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
app.include_router(catalog_router)
app.include_router(risk_assessment_router)
