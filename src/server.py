import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import Config, MODEL_ID, MODEL_REVISION
from .contract import parse_request
from .decision import analyze
from .inference import load_classifier


MAX_BODY = 160 * 1024
LOG = logging.getLogger("uvicorn.error")


def _json(status: int, data: dict) -> JSONResponse:
    return JSONResponse(data, status_code=status, headers={
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    })


async def _body(request: Request):
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        return _json(415, {"error": "expected_application_json"})
    contents = bytearray()
    async for part in request.stream():
        if len(contents) + len(part) > MAX_BODY:
            return _json(413, {"error": "body_too_large"})
        contents.extend(part)
    try:
        return parse_request(json.loads(contents))
    except (ValueError, RecursionError):
        return _json(422, {"error": "invalid_evidence", "version": 1})


async def _load(app: FastAPI, loader):
    try:
        app.state.classifier = await asyncio.to_thread(loader)
        LOG.info("Kev checkpoint loaded")
    except Exception as exc:
        LOG.error("Kev initialization failed (%s)", type(exc).__name__)


async def _decide(app: FastAPI, evidence):
    if app.state.classifier is None:
        return _json(503, {"error": "model_unavailable"})
    if app.state.busy.locked():
        return _json(429, {"error": "model_busy"})
    await app.state.busy.acquire()
    future = asyncio.get_running_loop().run_in_executor(None, analyze, evidence, app.state.classifier)
    future.add_done_callback(lambda _: app.state.busy.release())
    try:
        return _json(200, await asyncio.shield(future))
    except Exception as exc:
        LOG.error("Kev classification failed (%s)", type(exc).__name__)
        return _json(503, {"error": "classification_unavailable"})


def create_app(loader=load_classifier) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        app.state.classifier = None
        app.state.busy = asyncio.Lock()
        load = asyncio.create_task(_load(app, loader))
        try:
            yield
        finally:
            load.cancel()
            with suppress(asyncio.CancelledError):
                await load

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health/live")
    async def live():
        return _json(200, {"status": "alive"})

    @app.get("/health")
    async def health():
        ready = app.state.classifier is not None
        return _json(200 if ready else 503, {
            "status": "ready" if ready else "unavailable", "model": MODEL_ID, "revision": MODEL_REVISION,
        })

    @app.post("/v1/decisions")
    async def decision(request: Request):
        evidence = await _body(request)
        return evidence if isinstance(evidence, JSONResponse) else await _decide(app, evidence)

    return app


if __name__ == "__main__":
    config = Config.from_env()
    uvicorn.run(create_app(), host=config.host, port=config.port, server_header=False, access_log=False)
