"""Minans backend — FastAPI uygulaması."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import init_models
from .errors import register_error_handlers
from .routers import (
    assets,
    auth,
    cards,
    goals,
    insights,
    market,
    net_worth,
    push,
    recurring_payments,
    stats,
    transactions,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # AUTO_CREATE_TABLES=1 ise tabloları oluştur (geliştirme kolaylığı).
    if os.getenv("AUTO_CREATE_TABLES", "1") == "1":
        await init_models()
    yield


app = FastAPI(title="Minans API", version="1.0.0", lifespan=lifespan)


# Tüm endpoint'ler küçük JSON gövdeleri alır; daha büyüğü kötüye kullanımdır.
MAX_BODY_BYTES = 64 * 1024


@app.middleware("http")
async def limit_request_body(request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
        return JSONResponse(
            status_code=413,
            content={
                "error": {"code": "payload-too-large", "message": "İstek gövdesi çok büyük."}
            },
        )
    return await call_next(request)


@app.middleware("http")
async def no_cache_api_responses(request, call_next):
    # /api yanıtları kişisel finans verisi içerir; ara proxy'ler cache'lemesin.
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store, private"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_error_handlers(app)

for module in (
    auth,
    transactions,
    stats,
    goals,
    assets,
    cards,
    recurring_payments,
    insights,
    market,
    net_worth,
    push,
):
    app.include_router(module.router)


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}
