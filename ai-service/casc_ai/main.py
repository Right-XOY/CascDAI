"""Internal-only read API. Reuse Django model mappings and a read-only DB connection."""

import json
import logging
import os
from secrets import compare_digest
from typing import Literal
from uuid import UUID

import django
from django.conf import settings
from django.db import close_old_connections, connection
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
django.setup()
# Django must initialize the model registry before importing ORM readers.
# ruff: noqa: E402
from apps.disaster.models import AnalysisSnapshot, ThresholdRule, WarningPolicy
from common.api import trace_id

from .readings import read
from .schema import Preview, Reading, Scenario


def require_service(request: Request):
    token = request.headers.get("X-Service-Token", "")
    if not settings.AI_SERVICE_TOKEN or not compare_digest(
        token.encode(), settings.AI_SERVICE_TOKEN.encode()
    ):
        raise HTTPException(401, "unauthorized")


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
router = APIRouter(prefix="/internal/v1", dependencies=[Depends(require_service)])


@app.middleware("http")
async def tracing(request, call_next):
    request.state.trace = trace_id(request.headers.get("X-Trace-Id"))
    response = await call_next(request)
    response.headers["X-Trace-Id"] = request.state.trace
    return response


@app.exception_handler(StarletteHTTPException)
@app.exception_handler(RequestValidationError)
async def error(request, exc):
    code = getattr(exc, "detail", "invalid_request")
    return JSONResponse(
        dict(code=code, message="读模型请求失败", detail=None, trace_id=request.state.trace),
        status_code=getattr(exc, "status_code", 422),
    )


@router.get("/healthz")
def health():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return {"status": "ok"}
    finally:
        close_old_connections()


def query(request, snapshot_id, kind, policy_id, rule_ids, **options):
    try:
        snapshot = AnalysisSnapshot.objects.filter(pk=snapshot_id).first()
        if not snapshot:
            raise HTTPException(404, "snapshot_not_found")
        if snapshot.status != "succeeded":
            raise HTTPException(409, "snapshot_unavailable")
        if snapshot.contract_version != "1.0" or snapshot.payload.get("contract_version") != "1.0":
            raise HTTPException(422, "unsupported_contract")
        event_type = snapshot.payload["event"]["disaster_type"]
        policies = WarningPolicy.objects.filter(event_type=event_type)
        policy = (
            policies.filter(pk=policy_id) if policy_id else policies.filter(is_active=True)
        ).first()
        if not policy:
            raise HTTPException(404, "policy_not_found")
        qs = ThresholdRule.objects.filter(event_type=event_type)
        rules = list(
            (qs.filter(pk__in=rule_ids) if rule_ids else qs.filter(is_active=True)).order_by(
                "metric_key"
            )
        )
        if rule_ids and (
            len(rules) != len(rule_ids) or len(set(r.metric_key for r in rules)) != len(rules)
        ):
            raise HTTPException(422, "invalid_threshold_ids")
        result = read(snapshot, policy, rules, kind, **options)
        logging.getLogger("cascdai").info(
            json.dumps(
                dict(
                    trace_id=request.state.trace,
                    snapshot_id=str(snapshot_id),
                    policy_version=policy.version,
                    rules=[b["rule_ids"] for b in result["technical"].get("rules", [])],
                )
            )
        )
        return result
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(422, "invalid_analysis_input") from exc
    finally:
        close_old_connections()


@router.get("/snapshots/{snapshot_id}/{kind}", response_model=Reading)
def reading(
    request: Request,
    snapshot_id: UUID,
    kind: Literal["overview", "signals", "rulers", "warning", "simulation"],
    policy_id: UUID | None = None,
    threshold_ids: list[UUID] = Query(default=[], max_length=100),
    metric_key: str | None = None,
):
    return query(request, snapshot_id, kind, policy_id, threshold_ids, metric_key=metric_key)


@router.post("/snapshots/{snapshot_id}/scenarios", response_model=Reading)
def trial(
    request: Request,
    snapshot_id: UUID,
    body: Scenario,
    policy_id: UUID | None = None,
    threshold_ids: list[UUID] = Query(default=[], max_length=100),
):
    return query(request, snapshot_id, "scenarios", policy_id, threshold_ids, params=body.params)


@router.post("/warning-policies/{policy_id}/preview", response_model=Reading)
def preview(request: Request, policy_id: UUID, body: Preview):
    try:
        return query(
            request,
            UUID(body.snapshot_id),
            "warning",
            policy_id,
            [UUID(x) for x in body.threshold_ids],
        )
    except ValueError as exc:
        raise HTTPException(422, "invalid_identifier") from exc


app.include_router(router)
