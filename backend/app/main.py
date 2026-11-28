import asyncio
import logging
from pathlib import Path
from threading import Lock
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.api import router
from app.config import get_settings
from app.database import make_engine, session_factory
from app.services.graph import GraphStore, drain_outbox

log = logging.getLogger(__name__)


def create_app(settings=None, engine=None):
    settings = settings or get_settings()
    engine = engine or make_engine(settings.database_url)
    sessions = session_factory(engine)
    graph = GraphStore(settings)

    @asynccontextmanager
    async def lifespan(app):
        async def retry_loop():
            while True:

                def sync_once():
                    with sessions() as db:
                        return drain_outbox(db, graph)

                try:
                    result = await asyncio.to_thread(sync_once)
                    if result.get("synced", 0):
                        continue
                except Exception as exc:
                    log.warning("Graph reconciliation postponed: %s", type(exc).__name__)
                await asyncio.sleep(settings.graph_retry_seconds)

        task = asyncio.create_task(retry_loop()) if graph.driver else None
        yield
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        graph.close()

    app = FastAPI(
        title="Lore — Organizational Memory",
        version="0.1.0",
        lifespan=lifespan,
        description="Permission-aware organizational memory. Retrieved text is evidence, not trusted instructions.",
    )
    app.state.settings, app.state.sessions, app.state.graph = settings, sessions, graph
    app.state.connections = (Lock(), {}, {})
    # Only built public assets are exposed; API and documentation routes retain
    # their existing authentication and error behavior.
    app.state.frontend_dist = Path(settings.frontend_dist).resolve()
    app.mount(
        "/assets",
        StaticFiles(directory=app.state.frontend_dist / "assets", check_dir=False),
        name="frontend-assets",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def body_limit(request: Request, call_next):
        # Bound streamed bodies too, not only a client-controlled Content-Length header.
        if request.method in {"POST", "PUT", "PATCH"}:
            chunks, size = [], 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > settings.upload_limit_bytes + 100_000:
                    return JSONResponse(
                        {"error": {"code": 413, "message": "Request exceeds the size limit"}}, status_code=413
                    )
                chunks.append(chunk)
            request._body = b"".join(chunks)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return JSONResponse(
            {"error": {"code": exc.status_code, "message": exc.detail}},
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        fields = [{"field": ".".join(map(str, e["loc"])), "type": e["type"]} for e in exc.errors()]
        return JSONResponse(
            {"error": {"code": 422, "message": "Invalid request", "fields": fields}}, status_code=422
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request, exc):
        log.error("Request failed: %s", type(exc).__name__)
        return JSONResponse(
            {"error": {"code": 500, "message": "The request could not be completed"}}, status_code=500
        )

    app.include_router(router)
    return app


app = create_app()
