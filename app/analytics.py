"""Read-only GPIS deployment backed by packaged data and evidence."""

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT
from app.dashboard import configure_http, dashboard_router
from app.history import HistoryRepository
from app.punjab_scoring import VERSION
from app.repositories import JsonRepository


STATIC = ROOT / "app" / "static"


def create_analytics_app() -> FastAPI:
    repository = JsonRepository(ROOT / "data" / "curated" / "districts.json", VERSION)
    historical = HistoryRepository()
    historical.data()
    index_html = (STATIC / "index.html").read_text(encoding="utf-8").replace(
        '<body data-edition="full">', '<body data-edition="analytics">', 1
    )
    application = FastAPI(
        title="GPIS Analytics",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    configure_http(application)
    application.include_router(dashboard_router(repository, historical))

    @application.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "edition": "analytics", "repository": repository.name}

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index() -> str:
        return index_html

    @application.get("/static/index.html", include_in_schema=False)
    def static_index() -> RedirectResponse:
        return RedirectResponse("/")

    application.mount("/static", StaticFiles(directory=STATIC), name="static")
    return application


app = create_analytics_app()
