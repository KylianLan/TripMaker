from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path(settings.STORAGE_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.MAIL_OUTBOX_DIR).mkdir(parents=True, exist_ok=True)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="TripMaker API",
        version="1.0.0",
        description="API REST de génération, partage et guidage de mini roadtrips (IA locale + OpenStreetMap).",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix="/api/v1")

    if settings.SERVE_FRONTEND_DIR:
        front_dir = Path(settings.SERVE_FRONTEND_DIR)
        if front_dir.is_dir():
            assets_dir = front_dir / "assets"
            if assets_dir.is_dir():
                app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

            index_file = front_dir / "index.html"

            @app.get("/{full_path:path}", include_in_schema=False)
            async def serve_spa(full_path: str):
                if full_path.startswith("api/"):
                    raise HTTPException(status_code=404, detail="Endpoint introuvable.")
                candidate = (front_dir / full_path).resolve()
                if (
                    full_path
                    and candidate.is_file()
                    and str(candidate).startswith(str(front_dir.resolve()))
                ):
                    return FileResponse(candidate)
                if index_file.is_file():
                    return FileResponse(index_file)
                raise HTTPException(status_code=404, detail="Frontend index.html introuvable.")

    return app


app = create_app()
