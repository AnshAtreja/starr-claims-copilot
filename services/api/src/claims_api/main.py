"""FastAPI application entry point (`uvicorn claims_api.main:app`)."""

from fastapi import FastAPI

from claims_api import __version__

app = FastAPI(title="Starr Health Claims Copilot API", version=__version__)


@app.get("/healthz", tags=["ops"])
def healthz() -> dict[str, str]:
    """Liveness probe for Docker and the reverse proxy."""
    return {"status": "ok"}
