import logging
import os
import sys

import requests
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes import capture, chat, clients, canva_integrations, memories, orchestrator_agents, seo_brief, workflows, records

def _configure_app_logging() -> None:
    api_log = logging.getLogger("api")
    api_log.setLevel(logging.INFO)
    if not api_log.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
        api_log.addHandler(handler)
        api_log.propagate = False

    # ADD GLOBAL FILE LOGGING FOR DEBUGGING
    root_log = logging.getLogger()
    root_log.setLevel(logging.INFO)
    file_handler = logging.FileHandler("/home/user/SoftProdigy-Agents/sp_agents_BE/app_debug.log")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    root_log.addHandler(file_handler)

_configure_app_logging()

app = FastAPI(title="SP Agents", version="0.1.0")

_default_origins = "http://localhost:3873,http://127.0.0.1:3873,http://localhost:4200,http://127.0.0.1:4200"
_raw_cors = os.environ.get("CORS_ORIGINS")
if _raw_cors is None or not str(_raw_cors).strip():
    _raw_cors = _default_origins
_origins = [o.strip() for o in _raw_cors.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Accept",
        "Accept-Language",
        "Content-Language",
        "Content-Type",
        "Authorization",
        "X-Requested-With",
        "X-Google-Token",
        "X-Microsoft-Token",
    ],
    expose_headers=["Cache-Control", "Content-Type"],
)

app.include_router(seo_brief.router)
app.include_router(chat.router)
app.include_router(canva_integrations.router)
app.include_router(orchestrator_agents.router)
app.include_router(workflows.router)
app.include_router(clients.router)
app.include_router(memories.router)
app.include_router(capture.router)
app.include_router(records.router)

@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.exception_handler(requests.HTTPError)
async def http_error_handler(request: Request, exc: requests.HTTPError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})
