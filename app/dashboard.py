"""Shared HTTP behavior and read-only dashboard routes."""

import uuid

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from app.errors import GPISException
from app.history import HistoryRepository, citation_anchors
from app.repositories import GPISRepository
from app.schemas import (
    CensusRankingResponse,
    DistrictDetail,
    DistrictListResponse,
    FacilityKind,
    HealthCapacityTrendResponse,
    RankingResponse,
    TrendResponse,
)


def configure_http(application: FastAPI) -> None:
    @application.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @application.exception_handler(GPISException)
    async def gpis_error(request: Request, error: GPISException):
        return JSONResponse(
            status_code=error.status_code,
            content={"error": {"code": error.code, "message": str(error), "request_id": request.state.request_id}},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "The request did not match the API contract.",
                    "request_id": request.state.request_id,
                    "details": [
                        {key: value for key, value in item.items() if key != "ctx"}
                        for item in error.errors()
                    ],
                }
            },
        )


def dashboard_router(repository: GPISRepository, historical: HistoryRepository) -> APIRouter:
    router = APIRouter()
    @router.get('/api/v1/districts/{slug}/officeholders')
    def officeholders(slug: str):
        return historical.officeholders(slug)

    @router.get('/api/v1/districts/{slug}/history')
    def district_history(slug: str, metric: str = 'phs_hospitals_count', tenure: str | None = None):
        return historical.history(slug, metric, tenure)

    @router.get('/api/v1/evidence/{anchor_id}')
    def evidence(anchor_id: str):
        return historical.evidence(anchor_id)

    @router.get('/api/v1/evidence-assets/{filename}')
    def evidence_asset(filename: str):
        return FileResponse(historical.asset(filename), media_type='image/png')

    @router.get("/api/v1/districts", response_model=DistrictListResponse)
    def districts() -> DistrictListResponse:
        return DistrictListResponse(districts=repository.list_districts(), metadata=repository.metadata())

    @router.get("/api/v1/districts/{slug}", response_model=DistrictDetail)
    def district(slug: str) -> DistrictDetail:
        detail = dict(repository.get_district(slug))
        detail['evidence_anchors'] = {
            e['category']: citation_anchors(e['source_id'], e['locator'], e.get('id', ''))
            for e in detail['evidence']
        }
        return DistrictDetail.model_validate(detail)

    @router.get("/api/v1/census-rankings", response_model=CensusRankingResponse)
    def census_rankings(metric: str = Query(default="literacy_total_pct")) -> CensusRankingResponse:
        return CensusRankingResponse.model_validate(repository.census_ranking(metric))

    @router.get("/api/v1/rankings", response_model=RankingResponse)
    def ranking(category: str = Query(default="overall")) -> RankingResponse:
        return RankingResponse(category=category, rankings=repository.rankings(category))

    @router.get("/api/v1/districts/{slug}/trends/development-budget", response_model=TrendResponse)
    def development_budget_trend(slug: str) -> TrendResponse:
        return TrendResponse.model_validate(repository.development_trend(slug))

    @router.get(
        "/api/v1/districts/{slug}/trends/health-capacity",
        response_model=HealthCapacityTrendResponse,
    )
    def health_capacity_trend(slug: str, facility: FacilityKind = Query()) -> HealthCapacityTrendResponse:
        return HealthCapacityTrendResponse.model_validate(
            repository.health_capacity_trend(slug, facility)
        )

    return router
