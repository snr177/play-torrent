"""FastAPI application: API + media routes, and the built React frontend."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import APP_NAME, APP_VERSION
from .api.routes import api, media
from .security import LocalOnlyMiddleware
from .service import AppService

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def create_app(service_factory=AppService, base_url: Optional[str] = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        svc = service_factory()
        if base_url:
            svc.watch.base_url = base_url
        app.state.service = svc
        svc.start()
        try:
            yield
        finally:
            await svc.stop()

    app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.add_middleware(LocalOnlyMiddleware)
    app.include_router(api)
    app.include_router(media)

    if (FRONTEND_DIST / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str):
            # Client-side routes (/library, /watch/…) all load the same page.
            candidate = (FRONTEND_DIST / path).resolve()
            if path and candidate.is_file() and FRONTEND_DIST in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")
    else:
        @app.get("/", include_in_schema=False)
        async def not_built():
            return HTMLResponse(
                "<h2>Frontend not built</h2><p>Run <code>cd frontend && npm install && npm run build</code>, "
                "or start the dev server with <code>npm run dev</code>.</p>"
            )
    return app
