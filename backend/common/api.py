import hashlib
import json
import logging
import re
import uuid

from django.core.exceptions import ValidationError as ModelError
from django.db import IntegrityError
from django.http import JsonResponse
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, BasePermission

logger = logging.getLogger("cascdai")


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, default=str, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


def trace_id(value):
    return value if value and re.fullmatch(r"[A-Za-z0-9._-]{1,80}", value) else uuid.uuid4().hex


class TraceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.trace_id = trace_id(request.headers.get("X-Trace-Id"))
        response = self.get_response(request)
        if (
            request.path.startswith("/api/")
            and response.status_code >= 400
            and not hasattr(response, "data")
        ):
            response = JsonResponse(
                dict(code="http_error", message="请求失败", detail=None, trace_id=request.trace_id),
                status=response.status_code,
            )
        response["X-Trace-Id"] = request.trace_id
        logger.info(
            json.dumps(
                dict(trace_id=request.trace_id, path=request.path, status=response.status_code)
            )
        )
        return response


class Page(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class HasRole(BasePermission):
    def has_permission(self, request, view):
        role = getattr(getattr(request.user, "profile", None), "role", None)
        roles = getattr(view, "roles", ("expert", "field_officer", "admin"))
        if request.method not in SAFE_METHODS:
            roles = getattr(view, "write_roles", roles)
        return role in roles


class Problem(APIException):
    def __init__(self, code, message, status=400):
        self.status_code = status
        self.default_code = code
        super().__init__(message, code)


def handle_error(exc, context):
    from rest_framework.views import exception_handler

    if isinstance(exc, IntegrityError):
        exc = Problem("conflict", "记录冲突，请重新读取版本", 409)
    elif isinstance(exc, ModelError):
        exc = ValidationError(exc.messages)
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = response.data
    message = detail.get("detail") if isinstance(detail, dict) else None
    response.data = dict(
        code=getattr(
            exc, "default_code", "not_found" if response.status_code == 404 else "request_error"
        ),
        message=str(message or "请求参数有误"),
        detail=detail,
        trace_id=context["request"].trace_id,
    )
    return response
