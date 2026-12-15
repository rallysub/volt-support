import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.middleware.base import RequestResponseEndpoint

from app.config import ROOT, Settings
from app.database import create_engine
from app.routers import auth, chat
from app.security import hash_password

logger = logging.getLogger("uvicorn.error").getChild("volt")
FRONTEND = ROOT / "frontend"
OPENAPI_URL = "/openapi.json"
VALIDATION_MESSAGES = {
    "missing": "Обязательное поле.",
    "string_pattern_mismatch": "Допустимы латинские буквы, цифры и подчёркивание.",
    "uuid_parsing": "Укажите идентификатор диалога в формате UUID.",
    "uuid_type": "Укажите идентификатор диалога в формате UUID.",
    "json_invalid": "Проверьте формат JSON.",
    "string_type": "Ожидается строка.",
    "value_error": "Поле не может быть пустым.",
}


def validation_message(error: dict[str, Any]) -> str:
    kind = error["type"]
    if kind == "string_too_short":
        minimum = error["ctx"]["min_length"]
        return "Поле не может быть пустым." if minimum == 1 else f"Минимальная длина: {minimum}."
    if kind == "string_too_long":
        return f"Максимальная длина: {error['ctx']['max_length']}."
    return VALIDATION_MESSAGES.get(kind, "Проверьте значение поля.")


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    engine = create_engine(config.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            app.state.dummy_hash = await hash_password("unused-password-for-login-timing")
            yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title="Вольт · Поддержка покупателей",
        version="1.0.0",
        description="Аккаунты, сообщения и история диалогов демонстрационного интернет-магазина электроники.",
        openapi_url=OPENAPI_URL,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = config
    app.state.db_sessions = async_sessionmaker(engine, expire_on_commit=False)

    @app.middleware("http")
    async def log_requests(request: Request, call_next: RequestResponseEndpoint) -> Response:
        started = perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        level = logging.WARNING if response.status_code >= 400 else logging.INFO
        logger.log(level, "%s %s %d %.1fms", request.method, path, response.status_code, 1000 * (perf_counter() - started))
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        detail = [
            {"loc": error["loc"], "msg": validation_message(error), "type": error["type"]}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.exception_handler(Exception)
    async def handle_server_error(request: Request, exc: Exception) -> JSONResponse:
        route = request.scope.get("route")
        logger.error(
            "%s %s 500",
            request.method,
            getattr(route, "path", request.url.path),
            exc_info=exc,
        )
        return JSONResponse(status_code=500, content={"detail": "На сервере произошла ошибка. Попробуйте ещё раз."})

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(FRONTEND / "index.html")

    @app.get("/docs", include_in_schema=False)
    async def docs() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=OPENAPI_URL,
            title=f"{app.title} · Swagger UI",
            swagger_js_url="/static/vendor/swagger/swagger-ui-bundle.js",
            swagger_css_url="/static/vendor/swagger/swagger-ui.css",
            swagger_favicon_url="/static/assets/bolt.png",
        )

    app.include_router(auth.router)
    app.include_router(chat.router)
    app.mount("/static", StaticFiles(directory=FRONTEND), name="frontend")
    return app
