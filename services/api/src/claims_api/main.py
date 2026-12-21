"""FastAPI application entry point (`uvicorn claims_api.main:app`)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI

from claims_api import __version__
from claims_api.eval_hook import router as eval_router
from claims_api.runtime import Runtime
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.logs import configure_logging
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage

ops = APIRouter(tags=["ops"])


@ops.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness probe for Docker and the reverse proxy."""
    return {"status": "ok"}


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resolved = settings or Settings()
        configure_logging(resolved.log_level)
        pool = await open_pool(resolved.database_url)
        try:
            async with pool.connection() as conn:
                await migrate(conn)
            storage = LocalStorage(Path(resolved.storage_local_root))
            app.state.runtime = Runtime(resolved, pool, storage)
            yield
        finally:
            await pool.close()

    app = FastAPI(title="Starr Health Claims Copilot API", version=__version__, lifespan=lifespan)
    app.include_router(ops)
    app.include_router(eval_router)
    return app


app = create_app()
