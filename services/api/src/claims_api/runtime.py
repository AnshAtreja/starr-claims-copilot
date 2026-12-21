"""What every request handler shares: settings, the database pool and file storage."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from claims_infra.db.pool import Pool
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage


@dataclass(frozen=True)
class Runtime:
    settings: Settings
    pool: Pool
    storage: LocalStorage


def get_runtime(request: Request) -> Runtime:
    runtime: Runtime = request.app.state.runtime
    return runtime


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
