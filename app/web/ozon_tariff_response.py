import gzip
from datetime import date

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from app.application.json_representation import JsonBytes
from app.config import settings
from app.core.request_profile import CacheState, cache_state, response_sizes
from app.economics.ozon_logistics_volume import tariff_options
from app.infrastructure.ozon_logistics_tariffs import CATALOG as LOGISTICS_CATALOG
from app.infrastructure.ozon_tariff_catalog import CATALOG
from app.web.json_gzip import EncodingPreferences


def _commission_json() -> JsonBytes:
    body = CATALOG.model_dump_json(by_alias=True).encode()
    compressed = (
        gzip.compress(body, compresslevel=settings.json_gzip_level, mtime=0)
        if settings.ozon_json_gzip
        else b""
    )
    return JsonBytes(body, compressed)


def _logistics_json() -> tuple[bytes, ...]:
    if LOGISTICS_CATALOG is None:
        return (tariff_options(None, date.min).model_dump_json(by_alias=True).encode(),)
    active = tariff_options(LOGISTICS_CATALOG, LOGISTICS_CATALOG.effective_from)
    return tuple(
        item.model_dump_json(by_alias=True).encode()
        for item in (active.model_copy(update={"available": False}), active)
    )


COMMISSION_JSON = _commission_json() if settings.ozon_tariff_response_cache_enabled else None
LOGISTICS_JSON = _logistics_json() if settings.ozon_tariff_response_cache_enabled else ()


def commission_tariff_response(request: Request) -> Response | None:
    if COMMISSION_JSON is None:
        return None
    cache_state("commission_tariffs", CacheState.HIT)
    policy = getattr(request.state, "json_gzip_policy", None)
    if (
        COMMISSION_JSON.gzip_body
        and policy is not None
        and policy[1] == settings.json_gzip_level
        and "range" not in request.headers
    ):
        prefs = EncodingPreferences.read(request.headers)
        if prefs.prefers_gzip and (len(COMMISSION_JSON.body) >= policy[0] or not prefs.permits("identity")):
            response_sizes(len(COMMISSION_JSON.body), len(COMMISSION_JSON.gzip_body))
            return Response(
                COMMISSION_JSON.gzip_body,
                media_type=JSONResponse.media_type,
                headers={"Content-Encoding": "gzip"},
            )
    return Response(COMMISSION_JSON.body, media_type=JSONResponse.media_type)


def logistics_tariff_response(day: date) -> Response | None:
    if not LOGISTICS_JSON:
        return None
    cache_state("logistics_tariffs", CacheState.HIT)
    active = (
        LOGISTICS_CATALOG is not None
        and LOGISTICS_CATALOG.effective_from <= day <= LOGISTICS_CATALOG.effective_until
    )
    return Response(LOGISTICS_JSON[active], media_type=JSONResponse.media_type)
