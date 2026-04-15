from contextlib import asynccontextmanager
import asyncio
import logging
import time
from uuid import uuid4

from fastapi import FastAPI
from fastapi import Request

from app.config import get_settings
from app.database.connection import init_db
from app.log_context import reset_request_id, set_request_id
from app.routers.intake import router as intake_router
from app.routers.web import router as web_router
from app.services.queue_worker import run_queue_worker


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize the database before handling requests."""
    settings = get_settings()
    init_db(settings.database_path)
    logger.info("Database initialized at %s", settings.database_path)
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(run_queue_worker(stop_event))
    try:
        logger.info("Application startup completed")
        yield
    finally:
        logger.info("Application shutdown started")
        stop_event.set()
        await worker_task
        logger.info("Application shutdown completed")


app = FastAPI(
    title="E-commerce Order Intake MVP",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(web_router)
app.include_router(intake_router)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log basic request and response metadata."""
    started_at = time.perf_counter()
    request_id = request.headers.get("X-Request-ID", str(uuid4()))
    token = set_request_id(request_id)
    try:
        logger.info("HTTP request started: %s %s", request.method, request.url.path)
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "HTTP request completed: %s %s -> %s in %sms",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response
    finally:
        reset_request_id(token)


@app.get("/health")
def healthcheck() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "order-intake-backend",
    }
