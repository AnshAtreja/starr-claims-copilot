"""FastAPI application entry point (`uvicorn claims_api.main:app`)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI

from claims_api import __version__, eval_hook
from claims_api.runtime import Runtime
from claims_api.workbench import auth, chat, claim, decisions, metrics, queue, uploads
from claims_api.workbench.demo_users import seed_demo_users
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.logs import configure_logging
from claims_infra.rulesets import load_rulebook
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
        rulebook = load_rulebook(Path(resolved.rulesets_dir))
        pool = await open_pool(resolved.database_url)
        try:
            async with pool.connection() as conn:
                await migrate(conn)
            if resolved.seed_demo_users:
                await seed_demo_users(pool)
            storage = LocalStorage(
                Path(resolved.storage_local_root), keep_free_mb=resolved.storage_keep_free_mb
            )
            app.state.runtime = Runtime(resolved, pool, storage, rulebook)
            yield
        finally:
            await pool.close()

    app = FastAPI(title="Starr Health Claims Copilot API", version=__version__, lifespan=lifespan)
    app.include_router(ops)
    for part in (eval_hook, auth, queue, uploads, claim, decisions, chat, metrics):
        app.include_router(part.router)
    return app


app = create_app()
