from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.container import ApplicationContainer
from app.core.logging_config import configure_logging
from app.jobs.background import lifespan
from app.web.json_gzip import JsonGzipMiddleware, ozon_json_scope
from app.web.middleware import AuthenticationMiddleware, request_logging_middleware
from app.web.routers import ROUTERS


def create_app(container: ApplicationContainer | None = None) -> FastAPI:
    configure_logging()
    application = FastAPI(lifespan=lifespan)
    application.state.container = container or ApplicationContainer()
    application.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")
    application.add_middleware(AuthenticationMiddleware)
    if settings.ozon_json_gzip:
        application.add_middleware(
            JsonGzipMiddleware,
            matches=ozon_json_scope,
            minimum_size=settings.json_gzip_min_bytes,
            level=settings.json_gzip_level,
        )
    application.middleware("http")(request_logging_middleware)
    if settings.profile_http:
        from app.web.request_profile import RequestProfileMiddleware

        application.add_middleware(RequestProfileMiddleware)
    for router in ROUTERS:
        application.include_router(router)
    return application


app = create_app()
