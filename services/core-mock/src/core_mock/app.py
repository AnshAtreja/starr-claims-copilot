"""The mock core over HTTP: `POST /core`, slow like the real one, and busy as often as asked."""

import asyncio
import random

from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse

from core_mock.soap import read_call, write_fault, write_reply
from core_mock.system import CoreFaultError, CoreSystem


def create_app(
    core: CoreSystem, *, latency: tuple[float, float] = (2.0, 6.0), busy_rate: float = 0.0
) -> FastAPI:
    app = FastAPI(title="Mock of the Starr Health core", docs_url=None, redoc_url=None)

    @app.get("/", response_class=PlainTextResponse)
    async def about() -> str:
        return "Mock of the Starr Health core: made-up answers. POST SOAP 1.1 envelopes to /core."

    @app.post("/core")
    async def soap(request: Request) -> Response:
        content, status = _answer(core, await request.body(), request, busy_rate)
        # The work is done before the wait, so a caller that stops waiting loses only the answer.
        await asyncio.sleep(random.uniform(*latency))
        return Response(content, status, media_type="text/xml; charset=utf-8")

    return app


def _answer(core: CoreSystem, body: bytes, request: Request, busy_rate: float) -> tuple[bytes, int]:
    try:
        operation, values = read_call(body, request.headers.get("soapaction"))
        if random.random() < busy_rate:
            raise CoreFaultError("SYSTEM_BUSY")
        return write_reply(operation, core.call(operation, values)), 200
    except CoreFaultError as fault:
        return write_fault(fault), 500  # SOAP 1.1 sends every fault as an HTTP 500
