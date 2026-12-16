# 平台地基与契约 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭建 CascDAI 可运行的开发地基：单机 Docker Compose 环境、Django/DRF/Celery 骨架、PostGIS 核心数据模型、JWT 角色权限、版本化分析快照契约与可重复种子数据，使后续 ai-service、离线流水线和前端可以基于稳定接口开发。

**Architecture:** 快照驱动分层（方案 A）。本计划只做平台地基与契约，不实现 ai-service 规则引擎、离线算法流水线和前端页面；四份设计文档是唯一规格来源。新增加两个轻量 Django app：`apps.accounts`（用户角色与认证）与 `apps.audit`（审计日志），其余业务模型按设计放入 `disaster`、`knowledge`、`llm`、`report`。

**Tech Stack:** Python 3.12、Django 5.1、Django REST Framework 3.15、SimpleJWT、Celery 5.4、PostgreSQL 16 + PostGIS 3.4、RabbitMQ 3.13、Redis 7、Docker Compose（v2.20+）、pytest + pytest-django。

**Spec:**
- [backend-design.md](../../../design/backend-design.md)
- [database-design.md](../../../design/database-design.md)
- [ai-service-design.md](../../../design/ai-service-design.md)（§2 快照契约、§4 预警规则 DSL）
- [fronted-design.md](../../../design/fronted-design.md)（仅作为后续约束参考，前端不在本计划）

## Global Constraints

- 单机 Docker Compose 部署，不使用 K8s；部署配置统一放在 `deploy/`（子目录 `docker/`、`compose/`、`infra/`）。
- Celery 配置统一放在 `backend/config/celery.py`，避免与 settings 形成循环依赖；领域任务定义在各 app 的 `tasks.py`，由 autodiscover 自动发现。
- 所有时间字段使用 `timestamptz`，Django 配置 `TIME_ZONE = "Asia/Shanghai"`、`USE_TZ = True`；预警/预报时间锚点一律使用快照 `evaluation_time`，不使用服务器当前时间。
- 对外 API 统一前缀 `/api/v1`；错误响应统一 `{code, message, detail, trace_id}`；列表分页默认 20、最大 100。
- 快照 `payload.contract_version` 当前为 `"1.0"`；未知版本或缺少必填字段必须明确报错，禁止静默写入。
- 快照 `succeeded` 后不可修改；同一事件同一时刻最多一个 `is_active=True` 的快照（数据库部分唯一约束保证）。
- 种子数据必须可重复执行：不重复建行、不覆盖已被人工修改的配置与已有用户密码。
- 角色固定三类：`field_officer`（一线人员）、`expert`（专家）、`admin`（管理员）。
- LLM 只做解释、不参与数值判定；本计划不接入 LLM 服务。

## Review Focus

按“最可能让使用者或后续计划踩坑”的顺序排列，每条在本计划的任务中都有对应测试：

1. **快照契约漂移**：未知 `contract_version` 或缺少 `meta.evaluation_time` 的载荷必须被拒绝并给出字段路径，不能落库（Task 7 测试）。
2. **激活版本并发冲突**：同一事件/规则/策略出现第二条 `is_active=True` 记录必须由数据库约束拒绝，不能只靠应用层判断（Task 4、5、6 测试）。
3. **认证与角色边界**：未登录访问受保护接口返回统一错误信封且透传 `X-Trace-Id`；一线人员不得通过管理员/专家权限，缺失 profile 的用户按无角色拒绝（Task 3 测试）。
4. **种子幂等与不覆盖人工配置**：连续执行 `seed_demo` 两次数据量不变，人工改过的阈值释义不被重置，已有用户密码不被改写（Task 8 测试）。
5. **PostGIS 迁移在全新测试库可用**：空库执行迁移能启用 `postgis` 扩展、完成全部表和部分唯一索引创建，`makemigrations --check` 无遗漏（Task 4、8 验证）。

---

### Task 1: 开发基础设施与 Compose 编排

**Files:**
- Modify: `.env.example`、`.gitignore`、`backend/pyproject.toml`、`pyproject.toml`、`Makefile`、`docker-compose.yml`、`deploy/compose/docker-compose.dev.yml`、`deploy/docker/backend/Dockerfile`、`deploy/infra/postgres/init.sql`、`deploy/infra/redis/redis.conf`
- Create: `contracts/.gitkeep`（保证 `COPY contracts /contracts` 在契约文件加入前也可构建）
- Test: 无测试文件；用 `docker compose config` 与依赖服务健康检查验证

**Interfaces:**
- Consumes: 无
- Produces: 环境变量约定（见 Step 1）、`backend`/`worker` 容器构建方式、Makefile 目标 `dev-up`/`dev-down`/`migrate`/`test`/`seed`/`shell`/`logs`。后续任务全部在 `backend` 容器内执行命令。

- [ ] **Step 1: 写 `.env.example`（完整变量清单）**

```env
POSTGRES_DB=cascdai
POSTGRES_USER=cascdai
POSTGRES_PASSWORD=change-me
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
RABBITMQ_DEFAULT_USER=cascdai
RABBITMQ_DEFAULT_PASS=change-me
RABBITMQ_HOST=rabbitmq
CELERY_BROKER_URL=amqp://cascdai:change-me@rabbitmq:5672//
REDIS_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1
DJANGO_SECRET_KEY=dev-insecure-secret-key
DJANGO_DEBUG=true
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,backend
DJANGO_SETTINGS_MODULE=config.settings.development
ARTIFACTS_ROOT=/artifacts
SNAPSHOT_CONTRACT_PATH=/contracts/snapshot.schema.json
SEED_ADMIN_PASSWORD=dev-admin-pass
SEED_EXPERT_PASSWORD=dev-expert-pass
SEED_OFFICER_PASSWORD=dev-officer-pass
LLM_BASE_URL=
LLM_API_KEY=
LLM_MODEL=
```

- [ ] **Step 2: 写 `backend/pyproject.toml` 与根 `pyproject.toml`**

`backend/pyproject.toml`：

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "cascdai-backend"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "Django>=5.1,<5.2",
  "djangorestframework>=3.15,<3.16",
  "djangorestframework-simplejwt>=5.3,<5.5",
  "psycopg[binary]>=3.2,<3.3",
  "celery>=5.4,<5.5",
  "redis>=5.0,<6.0",
  "jsonschema>=4.23,<5.0",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.3,<9",
  "pytest-django>=4.9,<5",
]

[tool.setuptools.packages.find]
include = ["apps*", "config*", "common*"]

[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "config.settings.development"
python_files = ["test_*.py"]
testpaths = ["tests"]
addopts = "-q"
```

根 `pyproject.toml` 只放全局工具配置：

```toml
[tool.ruff]
line-length = 100
target-version = "py312"
```

- [ ] **Step 3: 写 Dockerfile、数据库/Redis 初始配置与 Compose**

`deploy/docker/backend/Dockerfile`：

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    binutils gdal-bin libgdal-dev libgeos-dev libproj-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend /app
COPY contracts /contracts
RUN pip install --no-cache-dir -e ".[dev]"

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
```

`deploy/infra/postgres/init.sql`：

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
```

`deploy/infra/redis/redis.conf`（开发环境无密码，仅单机内网使用）：

```
bind 0.0.0.0
protected-mode no
appendonly no
```

`deploy/compose/docker-compose.dev.yml`：

```yaml
name: cascdai

services:
  postgres:
    image: postgis/postgis:16-3.4
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ../../deploy/infra/postgres/init.sql:/docker-entrypoint-initdb.d/init.sql:ro
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 3s
      retries: 10

  rabbitmq:
    image: rabbitmq:3.13-management
    environment:
      RABBITMQ_DEFAULT_USER: ${RABBITMQ_DEFAULT_USER}
      RABBITMQ_DEFAULT_PASS: ${RABBITMQ_DEFAULT_PASS}
    ports:
      - "5672:5672"
      - "15672:15672"
    healthcheck:
      test: ["CMD", "rabbitmq-diagnostics", "-q", "ping"]
      interval: 10s
      timeout: 5s
      retries: 10

  redis:
    image: redis:7-alpine
    command: ["redis-server", "/usr/local/etc/redis/redis.conf"]
    volumes:
      - ../../deploy/infra/redis/redis.conf:/usr/local/etc/redis/redis.conf:ro
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 10

  backend:
    build:
      context: ../..
      dockerfile: deploy/docker/backend/Dockerfile
    env_file: ../../.env
    environment:
      SNAPSHOT_CONTRACT_PATH: /contracts/snapshot.schema.json
    volumes:
      - ../../backend:/app
      - ../../contracts:/contracts:ro
      - artifacts:/artifacts
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
      rabbitmq:
        condition: service_healthy
      redis:
        condition: service_healthy
    command: ["python", "manage.py", "runserver", "0.0.0.0:8000"]

  worker:
    build:
      context: ../..
      dockerfile: deploy/docker/backend/Dockerfile
    env_file: ../../.env
    environment:
      SNAPSHOT_CONTRACT_PATH: /contracts/snapshot.schema.json
    volumes:
      - ../../backend:/app
      - ../../contracts:/contracts:ro
      - artifacts:/artifacts
    depends_on:
      postgres:
        condition: service_healthy
      rabbitmq:
        condition: service_healthy
      redis:
        condition: service_healthy
    command: ["celery", "-A", "config", "worker", "-Q", "default,ingest,analysis,llm,report", "-l", "info"]

volumes:
  pgdata:
  artifacts:
```

根 `docker-compose.yml`：

```yaml
include:
  - deploy/compose/docker-compose.dev.yml
```

- [ ] **Step 4: 写 `Makefile`、`.gitignore` 与占位目录**

`.gitignore`（补全）：

```
.env
__pycache__/
*.pyc
.pytest_cache/
backend/staticfiles/
```

创建空文件 `contracts/.gitkeep`。

`Makefile`：

```makefile
.PHONY: dev-up dev-down migrate test seed shell logs

dev-up:
	docker compose up -d --build

dev-down:
	docker compose down

migrate:
	docker compose run --rm backend python manage.py migrate

test:
	docker compose run --rm backend pytest -q

seed:
	docker compose run --rm backend python manage.py seed_demo

shell:
	docker compose run --rm backend python manage.py shell

logs:
	docker compose logs -f backend worker
```

- [ ] **Step 5: 验证配置与基础依赖可启动**

Run: `Copy-Item .env.example .env`（本地首次；`.env` 已被 `.gitignore` 忽略或加入后者）后执行 `docker compose config --quiet`
Expected: 退出码 0，无输出

Run: `docker compose up -d postgres rabbitmq redis` 然后 `docker compose ps`
Expected: 三个服务均为 `healthy`（或 `running` 且健康检查通过）

- [ ] **Step 6: Commit**

```bash
git add .env.example .gitignore contracts/.gitkeep backend/pyproject.toml pyproject.toml Makefile docker-compose.yml deploy/compose/docker-compose.dev.yml deploy/docker/backend/Dockerfile deploy/infra/postgres/init.sql deploy/infra/redis/redis.conf
git commit -m "chore: scaffold compose dev env and backend dependencies"
```

---

### Task 2: Django 配置、Celery 与公共基础设施

**Files:**
- Modify: `backend/manage.py`、`backend/config/settings/base.py`、`backend/config/settings/development.py`、`backend/config/settings/production.py`、`backend/config/urls.py`、`backend/config/asgi.py`、`backend/config/celery.py`、`backend/config/__init__.py`
- Create: `backend/config/wsgi.py`、`backend/common/__init__.py`、`backend/common/models.py`、`backend/common/exceptions.py`、`backend/common/middleware.py`、`backend/common/pagination.py`、`backend/common/permissions.py`、`backend/common/views.py`
- Delete: 空的 `backend/config/settings/wsgi.py`（统一用 `config/wsgi.py`）
- Test: `backend/tests/conftest.py`、`backend/tests/test_health.py`、`backend/tests/test_celery_config.py`

**Interfaces:**
- Consumes: Task 1 的环境变量与容器
- Produces:
  - `config.celery.app`（`main == "cascdai"`，默认队列 `default`，任务路由固定 5 条）
  - `common.models.UUIDModel`（uuid 主键）、`common.models.TimeStampedModel`（`created_at`/`updated_at`）
  - `common.exceptions.exception_handler`（统一错误信封，读取 `request.trace_id`）
  - `common.middleware.TraceIdMiddleware`（读取或生成 `X-Trace-Id` 并回写响应头）
  - `common.pagination.StandardPagination`（`page_size=20`、`page_size_query_param="page_size"`、`max_page_size=100`）
  - `common.permissions.RoleRequired` / `IsAdmin` / `IsExpertOrAdmin`（`RoleRequired.allowed_roles: tuple[str, ...]`）
  - `GET /api/v1/health/` → `{"status": "ok", "service": "cascdai-backend"}`

- [ ] **Step 1: 写测试**

`backend/tests/conftest.py`：

```python
import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()
```

`backend/tests/test_health.py`：

```python
import pytest


@pytest.mark.django_db
def test_health_is_public(api_client):
    resp = api_client.get("/api/v1/health/")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "cascdai-backend"}


@pytest.mark.django_db
def test_trace_id_is_echoed(api_client):
    resp = api_client.get("/api/v1/health/", HTTP_X_TRACE_ID="trace-health-1")
    assert resp["X-Trace-Id"] == "trace-health-1"


@pytest.mark.django_db
def test_trace_id_is_generated_when_absent(api_client):
    resp = api_client.get("/api/v1/health/")
    assert len(resp["X-Trace-Id"]) == 32


def test_pagination_defaults():
    from common.pagination import StandardPagination

    paginator = StandardPagination()
    assert paginator.page_size == 20
    assert paginator.page_size_query_param == "page_size"
    assert paginator.max_page_size == 100
```

`backend/tests/test_celery_config.py`：

```python
from config.celery import app


def test_celery_app_name_and_default_queue():
    assert app.main == "cascdai"
    assert app.conf.task_default_queue == "default"


def test_celery_task_routes_are_frozen():
    routes = app.conf.task_routes
    assert routes["apps.disaster.tasks.run_ingest"]["queue"] == "ingest"
    assert routes["apps.disaster.tasks.run_analysis"]["queue"] == "analysis"
    assert routes["apps.disaster.tasks.run_simulation"]["queue"] == "analysis"
    assert routes["apps.llm.tasks.generate_report"]["queue"] == "llm"
    assert routes["apps.report.tasks.export_report"]["queue"] == "report"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `docker compose run --rm backend pytest -q`
Expected: FAIL（`config.settings.development` 未配置 / 导入失败）

- [ ] **Step 3: 实现 Django 配置、Celery 与公共模块**

`backend/manage.py`：

```python
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
```

`backend/config/settings/base.py` 要点：
- `SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-secret-key")`
- `DEBUG` 默认 False；`ALLOWED_HOSTS` 从 `DJANGO_ALLOWED_HOSTS` 逗号分隔读取
- `INSTALLED_APPS`：`django.contrib.admin`、`django.contrib.auth`、`django.contrib.contenttypes`、`django.contrib.sessions`、`django.contrib.messages`、`django.contrib.staticfiles`、`django.contrib.gis`、`rest_framework`、`apps.disaster`、`apps.knowledge`、`apps.llm`、`apps.report`
- `MIDDLEWARE`：`SecurityMiddleware`、`common.middleware.TraceIdMiddleware`、`SessionMiddleware`、`CommonMiddleware`、`CsrfViewMiddleware`、`AuthenticationMiddleware`、`MessageMiddleware`、`XFrameOptionsMiddleware`；DRF 无状态 API，`SessionMiddleware` 保留供 admin 使用
- `ROOT_URLCONF = "config.urls"`；`TEMPLATES` 使用 DjangoTemplates（admin 需要）
- `DATABASES["default"]`：`ENGINE = "django.contrib.gis.db.backends.postgis"`，`NAME/USER/PASSWORD/HOST/PORT` 读 `POSTGRES_*` 环境变量（`HOST` 默认 `postgres`、`PORT` 默认 `5432`）
- `AUTH_PASSWORD_VALIDATORS = []`（开发简化，生产由 `production.py` 覆盖或后续开启）
- `TIME_ZONE = "Asia/Shanghai"`、`USE_TZ = True`、`LANGUAGE_CODE = "zh-hans"`、`USE_I18N = True`
- `STATIC_URL = "/static/"`、`STATIC_ROOT = BASE_DIR / "staticfiles"`（`BASE_DIR = Path(__file__).resolve().parents[2]`，即 `/app`）
- `DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"`
- `REST_FRAMEWORK`：
  - `DEFAULT_AUTHENTICATION_CLASSES = ["rest_framework_simplejwt.authentication.JWTAuthentication"]`
  - `DEFAULT_PERMISSION_CLASSES = ["rest_framework.permissions.IsAuthenticated"]`
  - `DEFAULT_PAGINATION_CLASS = "common.pagination.StandardPagination"`
  - `EXCEPTION_HANDLER = "common.exceptions.exception_handler"`
- `SIMPLE_JWT`：`ACCESS_TOKEN_LIFETIME = timedelta(hours=8)`、`REFRESH_TOKEN_LIFETIME = timedelta(days=7)`
- Celery（供 `config_from_object(..., namespace="CELERY")` 读取）：
  - `CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "amqp://cascdai:change-me@rabbitmq:5672//")`
  - `CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://redis:6379/1")`
  - `CELERY_TASK_DEFAULT_QUEUE = "default"`
  - `CELERY_TASK_ACKS_LATE = True`、`CELERY_TASK_REJECT_ON_WORKER_LOST = True`、`CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True`
  - `CELERY_TASK_ROUTES`：`{"apps.disaster.tasks.run_ingest": {"queue": "ingest"}, "apps.disaster.tasks.run_analysis": {"queue": "analysis"}, "apps.disaster.tasks.run_simulation": {"queue": "analysis"}, "apps.llm.tasks.generate_report": {"queue": "llm"}, "apps.report.tasks.export_report": {"queue": "report"}}`

`development.py`：`from .base import *`，`DEBUG = True`，`ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")`。
`production.py`：`from .base import *`，`DEBUG = False`，`SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]`（缺失即启动失败），`ALLOWED_HOSTS = os.environ["DJANGO_ALLOWED_HOSTS"].split(",")`。

`backend/config/celery.py`：

```python
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

app = Celery("cascdai")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
```

`backend/config/__init__.py`：

```python
from .celery import app as celery_app

__all__ = ("celery_app",)
```

`backend/config/urls.py`：

```python
from django.contrib import admin
from django.urls import path

from common.views import HealthView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", HealthView.as_view(), name="health"),
]
```

`backend/config/wsgi.py` / `asgi.py`：标准 Django 入口，`os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")`（开发容器用 `runserver`，不影响）。

`common/models.py`：

```python
import uuid
from django.db import models


class UUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
```

`common/middleware.py`：`TraceIdMiddleware` 在 `request` 上设置 `trace_id = request.headers.get("X-Trace-Id") or uuid.uuid4().hex`，调用 `get_response` 后在响应上写 `response["X-Trace-Id"] = trace_id`。

`common/exceptions.py`：封装 DRF 默认 `exception_handler`；当响应存在时改写为：

```python
{
    "code": {401: "not_authenticated", 403: "permission_denied", 404: "not_found", 400: "validation_error"}.get(status, "error"),
    "message": str(response.data) if not isinstance(response.data, str) else response.data,
    "detail": response.data,
    "trace_id": getattr(context.get("request"), "trace_id", ""),
}
```

`common/pagination.py`：`class StandardPagination(PageNumberPagination)`，`page_size = 20`、`page_size_query_param = "page_size"`、`max_page_size = 100`。

`common/permissions.py`：

```python
from rest_framework.permissions import BasePermission


def user_role(user) -> str | None:
    if not getattr(user, "is_authenticated", False):
        return None
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


class RoleRequired(BasePermission):
    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        return user_role(request.user) in self.allowed_roles


class IsAdmin(RoleRequired):
    allowed_roles = ("admin",)


class IsExpertOrAdmin(RoleRequired):
    allowed_roles = ("expert", "admin")
```

`common/views.py`：

```python
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok", "service": "cascdai-backend"})
```

同时删除空的 `backend/config/settings/wsgi.py`。

- [ ] **Step 4: 运行测试确认通过**

Run: `docker compose run --rm backend pytest -q`
Expected: PASS（`test_health.py` 4 个用例 + `test_celery_config.py` 2 个用例全部通过）

- [ ] **Step 5: Commit**

```bash
git add backend/manage.py backend/config backend/common backend/tests
git commit -m "feat(backend): configure django, celery and shared error/trace infrastructure"
```

---

### Task 3: 用户扩展、认证与角色权限

**Files:**
- Create: `backend/apps/accounts/__init__.py`、`apps.py`、`models.py`、`serializers.py`、`views.py`、`urls.py`、`migrations/__init__.py` 以及生成的 `migrations/0001_initial.py`
- Modify: `backend/config/settings/base.py`（INSTALLED_APPS 增加 `apps.accounts`）、`backend/config/urls.py`（挂载认证与用户接口）
- Test: `backend/tests/test_accounts.py`、`backend/tests/test_error_envelope.py`

**Interfaces:**
- Consumes: Task 2 的 `common.exceptions`、`common.middleware`、`common.permissions`
- Produces:
  - `accounts.models.UserProfile`：`user`（OneToOne 主键，`related_name="profile"`）、`role`（默认 `field_officer`）、`display_name`、`org`、`created_at`、`updated_at`
  - `POST /api/v1/auth/login/` → `{"access", "refresh", "user": {"id", "username", "display_name", "role", "org"}}`
  - `POST /api/v1/auth/refresh/`
  - `GET /api/v1/users/me/`（需 Bearer token）→ 当前用户对象
  - 新用户创建时自动创建 `UserProfile`（默认 `field_officer`）

- [ ] **Step 1: 写测试**

`backend/tests/test_accounts.py`：

```python
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIRequestFactory

from apps.accounts.models import UserProfile
from common.permissions import IsAdmin, IsExpertOrAdmin

User = get_user_model()


@pytest.mark.django_db
def test_creating_user_creates_default_profile():
    user = User.objects.create_user(username="u1", password="pass12345")
    profile = UserProfile.objects.get(user=user)
    assert profile.role == "field_officer"


@pytest.mark.django_db
def test_login_returns_tokens_and_user_role(api_client):
    user = User.objects.create_user(username="expert1", password="pass12345")
    UserProfile.objects.filter(user=user).update(role="expert", display_name="张专家")

    resp = api_client.post(
        "/api/v1/auth/login/",
        {"username": "expert1", "password": "pass12345"},
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access" in body and "refresh" in body
    assert body["user"]["username"] == "expert1"
    assert body["user"]["role"] == "expert"
    assert body["user"]["display_name"] == "张专家"


@pytest.mark.django_db
def test_me_requires_token_and_returns_role(api_client):
    user = User.objects.create_user(username="officer1", password="pass12345")
    login = api_client.post(
        "/api/v1/auth/login/",
        {"username": "officer1", "password": "pass12345"},
        format="json",
    ).json()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login['access']}")
    resp = api_client.get("/api/v1/users/me/")
    assert resp.status_code == 200
    assert resp.json()["role"] == "field_officer"


@pytest.mark.django_db
def test_role_permissions():
    factory = APIRequestFactory()
    admin = User.objects.create_user(username="a1", password="pass12345")
    expert = User.objects.create_user(username="e1", password="pass12345")
    UserProfile.objects.filter(user=admin).update(role="admin")
    UserProfile.objects.filter(user=expert).update(role="expert")

    req_admin = factory.get("/")
    req_admin.user = admin
    req_expert = factory.get("/")
    req_expert.user = expert

    assert IsAdmin().has_permission(req_admin, None) is True
    assert IsAdmin().has_permission(req_expert, None) is False
    assert IsExpertOrAdmin().has_permission(req_expert, None) is True
    assert IsExpertOrAdmin().has_permission(req_admin, None) is True


def test_missing_profile_is_denied():
    factory = APIRequestFactory()
    user = User(username="noprofile")  # 未保存用户没有 profile 关联
    req = factory.get("/")
    req.user = user
    assert IsAdmin().has_permission(req, None) is False
```

`backend/tests/test_error_envelope.py`：

```python
import pytest


@pytest.mark.django_db
def test_unauthenticated_me_returns_envelope(api_client):
    resp = api_client.get("/api/v1/users/me/", HTTP_X_TRACE_ID="trace-err-1")
    assert resp.status_code == 401
    body = resp.json()
    assert set(body.keys()) == {"code", "message", "detail", "trace_id"}
    assert body["code"] == "not_authenticated"
    assert body["trace_id"] == "trace-err-1"
    assert resp["X-Trace-Id"] == "trace-err-1"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `docker compose run --rm backend pytest tests/test_accounts.py tests/test_error_envelope.py -q`
Expected: FAIL（`apps.accounts` 不存在 / 404）

- [ ] **Step 3: 实现 accounts app 与认证接口**

`apps/accounts/models.py`：

```python
from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    class Role(models.TextChoices):
        FIELD_OFFICER = "field_officer", "一线人员"
        EXPERT = "expert", "专家"
        ADMIN = "admin", "管理员"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="profile",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.FIELD_OFFICER)
    display_name = models.CharField(max_length=100, blank=True, default="")
    org = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
```

`apps/accounts/apps.py`：`class AccountsConfig(AppConfig): name = "apps.accounts"`。在 `models.py` 增加 `post_save` 接收者：`User` 创建且 `created=True` 且非 raw 时 `UserProfile.objects.get_or_create(user=instance)`（保存密码修改不重复建 profile）。

`serializers.py`：
- `UserMeSerializer`：字段 `id`（源 `pk`）、`username`、`display_name`、`role`、`org`，后三者为 `SerializerMethodField` 读取 `obj.profile`，无 profile 时分别回退 `obj.username`、`"field_officer"`、`""`。
- `LoginSerializer(TokenObtainPairSerializer)`：`validate` 调用父类后追加 `data["user"] = UserMeSerializer(self.user).data`；`get_token` 写入 `role` claim。

`views.py`：
- `LoginView(TokenObtainPairView)` 使用 `LoginSerializer`
- `RefreshView(TokenRefreshView)`
- `MeView(APIView)`：`permission_classes = [IsAuthenticated]`，`get` 返回 `UserMeSerializer(request.user).data`

`urls.py`：

```python
from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import LoginView, MeView

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path("users/me/", MeView.as_view(), name="users-me"),
]
```

在 `config/settings/base.py` 的 `INSTALLED_APPS` 加入 `apps.accounts`；在 `config/urls.py` 增加 `path("api/v1/", include("apps.accounts.urls"))`。生成迁移：

```bash
docker compose run --rm backend python manage.py makemigrations accounts
```

- [ ] **Step 4: 运行测试确认通过**

Run: `docker compose run --rm backend pytest tests/test_accounts.py tests/test_error_envelope.py tests/test_health.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/apps/accounts backend/config/settings/base.py backend/config/urls.py backend/tests/test_accounts.py backend/tests/test_error_envelope.py
git commit -m "feat(accounts): add user profile, jwt login and role permissions"
```

---

### Task 4: 事件、数据资产、快照与任务模型（disaster app）

**Files:**
- Create: `backend/apps/disaster/models.py`、`backend/apps/disaster/migrations/__init__.py`、`backend/apps/disaster/migrations/0001_enable_postgis.py` 以及后续生成的初始迁移
- Test: `backend/tests/test_disaster_models.py`

**Interfaces:**
- Consumes: `common.models.UUIDModel`、`common.models.TimeStampedModel`
- Produces: 模型 `Region`、`DisasterEvent`、`DataSource`、`Dataset`、`BatchJob`、`AnalysisSnapshot`、`SnapshotArtifact`（字段见 Step 3），后续所有任务引用这些模型名与字段名

- [ ] **Step 1: 写测试**

`backend/tests/test_disaster_models.py`：

```python
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction

from apps.disaster.models import (
    AnalysisSnapshot,
    BatchJob,
    DataSource,
    Dataset,
    DisasterEvent,
    Region,
    SnapshotArtifact,
)


def make_event():
    region = Region.objects.create(name="吉隆县", code=f"jilong-{uuid.uuid4().hex[:6]}", level="county")
    return DisasterEvent.objects.create(
        region=region,
        name="吉隆口岸 2026-08-26 链式灾害",
        disaster_type="chain",
        event_time=datetime(2026, 8, 26, 10, 30, tzinfo=dt_timezone(timedelta(hours=8))),
        location=Point(85.53, 28.29, srid=4326),
        gully_location=Point(85.37778, 28.27972, srid=4326),
        status="active",
    )


def make_snapshot(event, version=1, is_active=False):
    return AnalysisSnapshot.objects.create(
        event=event,
        version=version,
        contract_version="1.0",
        algorithm_version="seed-fixture",
        config_hash="seed-fixture-v1",
        status="succeeded",
        payload={"contract_version": "1.0"},
        is_active=is_active,
    )


@pytest.mark.django_db
def test_event_geometry_roundtrip():
    event = make_event()
    saved = DisasterEvent.objects.get(pk=event.pk)
    assert saved.location.x == pytest.approx(85.53)
    assert saved.location.y == pytest.approx(28.29)
    assert saved.gully_location.x == pytest.approx(85.37778)


@pytest.mark.django_db
def test_snapshot_event_version_unique():
    event = make_event()
    make_snapshot(event, version=1)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            make_snapshot(event, version=1)


@pytest.mark.django_db
def test_snapshot_only_one_active_per_event():
    event = make_event()
    make_snapshot(event, version=1, is_active=True)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            make_snapshot(event, version=2, is_active=True)


@pytest.mark.django_db
def test_batch_job_idempotency_key_unique_but_nullable():
    BatchJob.objects.create(job_type="ingest", queue="ingest", target_type="dataset")
    BatchJob.objects.create(job_type="ingest", queue="ingest", target_type="dataset")
    BatchJob.objects.create(job_type="ingest", queue="ingest", idempotency_key="k-1")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            BatchJob.objects.create(job_type="ingest", queue="ingest", idempotency_key="k-1")


@pytest.mark.django_db
def test_dataset_and_artifact_relations():
    source = DataSource.objects.create(name="吉隆气象观测站", source_type="in_situ")
    dataset = Dataset.objects.create(
        source=source, name="逐时观测", category="met", format="csv", storage_uri="artifacts/seed/met.csv"
    )
    assert list(source.datasets.all()) == [dataset]

    event = make_event()
    snapshot = make_snapshot(event, version=1, is_active=True)
    artifact = SnapshotArtifact.objects.create(
        snapshot=snapshot, kind="map_frame", name="overview.png", format="png", storage_uri="artifacts/seed/overview.png"
    )
    assert list(snapshot.artifacts.all()) == [artifact]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `docker compose run --rm backend pytest tests/test_disaster_models.py -q`
Expected: FAIL（`apps.disaster.models` 不存在）

- [ ] **Step 3: 实现模型与 PostGIS 启用迁移**

`apps/disaster/migrations/0001_enable_postgis.py`（手写）：

```python
from django.contrib.postgres.operations import CreateExtension
from django.db import migrations


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [CreateExtension("postgis")]
```

`apps/disaster/models.py` 字段与约束（字段名必须一致；`UUIDModel` 提供 `id`，`TimeStampedModel` 提供 `created_at/updated_at`，下列“仅 created_at”的模型只继承 `UUIDModel` 并加 `created_at = DateTimeField(auto_now_add=True)`）：

- `Region(UUIDModel, TimeStampedModel)`：`parent`（FK self，`null=True, blank=True, on_delete=SET_NULL, related_name="children"`）、`name`（max_length=100）、`code`（max_length=50）、`level`（max_length=20）、`boundary`（`MultiPolygonField(srid=4326, null=True, blank=True)`）；`Meta.ordering = ["name"]`。
- `DisasterEvent(UUIDModel, TimeStampedModel)`：`region`（FK Region，`on_delete=PROTECT, related_name="events"`）、`name`（max_length=200）、`disaster_type`（max_length=30，default="debris_flow"）、`chain_stages`（JSONField，default=list，blank=True）、`event_time`（DateTimeField）、`location`（`PointField(srid=4326)`）、`gully_location`（`PointField(srid=4326, null=True, blank=True)`）、`status`（max_length=20，default="draft"）、`description`（TextField，blank=True，default=""）；索引：`fields=["status"]`、`fields=["region"]`、`fields=["-event_time"]`；`Meta.ordering = ["-event_time"]`。
- `DataSource(UUIDModel, TimeStampedModel)`：`name`（max_length=100，unique=True）、`source_type`（max_length=50）、`provider`（max_length=100，blank=True，default=""）、`description`（TextField，blank=True，default=""）、`config`（JSONField，default=dict，blank=True）、`is_active`（BooleanField，default=True）。
- `Dataset(UUIDModel, TimeStampedModel)`：`source`（FK DataSource，`on_delete=PROTECT, related_name="datasets"`）、`name`（max_length=200）、`category`（max_length=50）、`format`（max_length=20）、`crs`（max_length=20，blank=True，default=""）、`temporal_start`/`temporal_end`（DateTimeField，null=True，blank=True）、`spatial_extent`（`PolygonField(srid=4326, null=True, blank=True)`）、`storage_uri`（TextField）、`checksum`（max_length=64，blank=True，default=""）、`size_bytes`（BigIntegerField，default=0）、`quality_summary`（JSONField，default=dict，blank=True）、`metadata`（JSONField，default=dict，blank=True）、`status`（max_length=20，default="ready"）、`ingested_at`（DateTimeField，null=True，blank=True）；索引：`fields=["source"]`、`fields=["category"]`、`fields=["status"]`。
- `BatchJob(UUIDModel)`：`created_at`（auto_now_add）、`job_type`（max_length=30）、`queue`（max_length=30）、`target_type`（max_length=50，blank=True，default=""）、`target_id`（UUIDField，null=True，blank=True）、`status`（max_length=20，default="queued"）、`progress`（PositiveSmallIntegerField，default=0）、`idempotency_key`（CharField(max_length=128, unique=True, null=True, blank=True)）、`params`（JSONField，default=dict，blank=True）、`result`（JSONField，default=dict，blank=True）、`log_uri`（TextField，blank=True，default=""）、`error_message`（TextField，blank=True，default=""）、`created_by`（FK settings.AUTH_USER_MODEL，null=True，blank=True，on_delete=SET_NULL）、`started_at`/`finished_at`（DateTimeField，null=True，blank=True）；索引：`fields=["job_type", "status"]`、`fields=["target_type", "target_id"]`、`fields=["-created_at"]`。
- `AnalysisSnapshot(UUIDModel, TimeStampedModel)`：`event`（FK DisasterEvent，`on_delete=CASCADE, related_name="snapshots"`）、`version`（PositiveIntegerField）、`contract_version`（max_length=20）、`algorithm_version`（max_length=50）、`config_hash`（max_length=64）、`status`（max_length=20，default="pending"）、`payload`（JSONField，default=dict）、`summary`（JSONField，default=dict，blank=True）、`is_active`（BooleanField，default=False）、`evaluation_time`（DateTimeField，null=True，blank=True）、`data_until`（DateTimeField，null=True，blank=True）、`generated_at`（DateTimeField，null=True，blank=True）、`created_by`（FK user，null=True，blank=True，SET_NULL）；约束：`UniqueConstraint(fields=["event", "version"], name="uniq_snapshot_event_version")`、`UniqueConstraint(fields=["event"], condition=Q(is_active=True), name="uniq_active_snapshot_per_event")`；索引：`fields=["event", "status", "-generated_at"]`、`fields=["event", "algorithm_version", "config_hash"]`；`Meta.ordering = ["-version"]`。
- `SnapshotArtifact(UUIDModel)`：`created_at`、`snapshot`（FK AnalysisSnapshot，`on_delete=CASCADE, related_name="artifacts"`）、`kind`（max_length=30）、`name`（max_length=200）、`format`（max_length=20）、`storage_uri`（TextField）、`bounds`（JSONField，null=True，blank=True）、`metadata`（JSONField，default=dict，blank=True）、`size_bytes`（BigIntegerField，default=0）；索引：`fields=["snapshot", "kind"]`。

生成迁移：

```bash
docker compose run --rm backend python manage.py makemigrations disaster
```

- [ ] **Step 4: 运行测试确认通过**

Run: `docker compose run --rm backend pytest tests/test_disaster_models.py -q`
Expected: PASS（6 个用例）

- [ ] **Step 5: Commit**

```bash
git add backend/apps/disaster/models.py backend/apps/disaster/migrations backend/tests/test_disaster_models.py
git commit -m "feat(disaster): add event, dataset, snapshot and job models with postgis"
```

---

### Task 5: 阈值规则、预警策略与评估模型

**Files:**
- Modify: `backend/apps/disaster/models.py`（新增 3 个模型）
- Create: 生成的 `backend/apps/disaster/migrations/0002_*.py`
- Test: `backend/tests/test_warning_models.py`

**Interfaces:**
- Consumes: Task 4 的 `AnalysisSnapshot`
- Produces: `ThresholdRule`、`WarningPolicy`、`WarningAssessment`（下游 ai-service 计划将按其字段读取配置与写评估结果）

- [ ] **Step 1: 写测试**

`backend/tests/test_warning_models.py`：

```python
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction

from apps.disaster.models import (
    AnalysisSnapshot,
    DisasterEvent,
    Region,
    ThresholdRule,
    WarningAssessment,
    WarningPolicy,
)


def make_snapshot():
    region = Region.objects.create(name="吉隆县", code=f"r-{uuid.uuid4().hex[:6]}", level="county")
    event = DisasterEvent.objects.create(
        region=region,
        name="事件",
        event_time=datetime(2026, 8, 26, 10, 30, tzinfo=dt_timezone(timedelta(hours=8))),
        location=Point(85.53, 28.29, srid=4326),
    )
    return AnalysisSnapshot.objects.create(
        event=event,
        version=1,
        contract_version="1.0",
        algorithm_version="seed",
        config_hash="cfg",
        status="succeeded",
        is_active=True,
    )


@pytest.mark.django_db
def test_threshold_rule_active_unique_per_metric():
    ThresholdRule.objects.create(
        event_type="debris_flow", metric_key="q_src", display_name="风险", plain_name="风险信号", version=1, is_active=True
    )
    ThresholdRule.objects.create(
        event_type="debris_flow", metric_key="q_src", display_name="风险", plain_name="风险信号", version=2, is_active=False
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ThresholdRule.objects.create(
                event_type="debris_flow", metric_key="q_src", display_name="风险", plain_name="风险信号", version=3, is_active=True
            )


@pytest.mark.django_db
def test_warning_policy_active_unique_per_event_type():
    WarningPolicy.objects.create(event_type="debris_flow", name="默认策略", version=1, is_active=True)
    WarningPolicy.objects.create(event_type="debris_flow", name="默认策略", version=2, is_active=False)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            WarningPolicy.objects.create(event_type="debris_flow", name="默认策略", version=3, is_active=True)


@pytest.mark.django_db
def test_warning_assessment_unique_and_json_roundtrip():
    snapshot = make_snapshot()
    WarningAssessment.objects.create(
        snapshot=snapshot,
        policy_id=uuid.uuid4(),
        policy_version=1,
        threshold_digest="digest-1",
        max_level=2,
        state="alert",
        windows={"L2": {"start": "2026-08-26T09:00:00+08:00"}},
        ruler_states={"q_src": {"state": "watch"}},
        plain_summary="当前处于警戒",
        computed_at=datetime(2026, 8, 26, 9, 0, tzinfo=dt_timezone(timedelta(hours=8))),
    )
    saved = WarningAssessment.objects.get()
    assert saved.windows["L2"]["start"] == "2026-08-26T09:00:00+08:00"
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            WarningAssessment.objects.create(
                snapshot=snapshot,
                policy_id=uuid.uuid4(),
                policy_version=1,
                threshold_digest="digest-1",
                computed_at=datetime(2026, 8, 26, 9, 5, tzinfo=dt_timezone(timedelta(hours=8))),
            )


@pytest.mark.django_db
def test_warning_assessment_max_level_bounded():
    snapshot = make_snapshot()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            WarningAssessment.objects.create(
                snapshot=snapshot,
                policy_id=uuid.uuid4(),
                policy_version=1,
                threshold_digest="digest-x",
                max_level=4,
                computed_at=datetime(2026, 8, 26, 9, 0, tzinfo=dt_timezone(timedelta(hours=8))),
            )
```

- [ ] **Step 2: 运行测试确认失败**

Run: `docker compose run --rm backend pytest tests/test_warning_models.py -q`
Expected: FAIL（`ThresholdRule` 等无法导入）

- [ ] **Step 3: 实现模型**

在 `apps/disaster/models.py` 追加（均继承 `UUIDModel`；`ThresholdRule`/`WarningPolicy` 同时继承 `TimeStampedModel`，`WarningAssessment` 仅加 `created_at`）：

- `ThresholdRule`：`event_type`（max_length=30，default="debris_flow"）、`metric_key`（max_length=50）、`display_name`（max_length=100）、`plain_name`（max_length=100）、`unit`（max_length=20，blank，default=""）、`direction`（max_length=20，default="higher_worse"）、`bands`（JSONField，default=list）、`thresholds`（JSONField，default=list，blank=True）、`plain_meaning_template`（TextField，blank，default=""）、`version`（PositiveIntegerField，default=1）、`is_active`（BooleanField，default=True）、`updated_by`（FK user，null，blank，SET_NULL）；约束：`UniqueConstraint(fields=["event_type","metric_key","version"], name="uniq_threshold_rule_version")`、部分唯一 `UniqueConstraint(fields=["event_type","metric_key"], condition=Q(is_active=True), name="uniq_active_threshold_rule")`；索引 `fields=["event_type","metric_key","is_active"]`。
- `WarningPolicy`：`event_type`（max_length=30，default="debris_flow"）、`name`（max_length=100）、`version`（PositiveIntegerField，default=1）、`policy_schema_version`（max_length=20，default="1.0"）、`levels`（JSONField，default=list）、`window_rules`（JSONField，default=dict）、`is_active`（BooleanField，default=True）、`updated_by`（FK user，null，blank，SET_NULL）；约束：`UniqueConstraint(fields=["event_type","version"], name="uniq_warning_policy_version")`、部分唯一 `UniqueConstraint(fields=["event_type"], condition=Q(is_active=True), name="uniq_active_warning_policy")`。
- `WarningAssessment`：`snapshot`（FK AnalysisSnapshot，CASCADE，related_name="assessments"）、`policy_id`（UUIDField）、`policy_version`（PositiveIntegerField）、`threshold_digest`（max_length=64）、`max_level`（PositiveSmallIntegerField，default=0）、`state`（max_length=20，default="normal"）、`windows`（JSONField，default=dict）、`ruler_states`（JSONField，default=dict）、`plain_summary`（TextField，blank，default=""）、`computed_at`（DateTimeField）；约束：`UniqueConstraint(fields=["snapshot","policy_version","threshold_digest"], name="uniq_assessment_snapshot_policy_digest")`、`CheckConstraint(condition=Q(max_level__lte=3), name="assessment_max_level_lte_3")`；索引 `fields=["snapshot","-computed_at"]`。

生成迁移：

```bash
docker compose run --rm backend python manage.py makemigrations disaster
```

- [ ] **Step 4: 运行测试确认通过**

Run: `docker compose run --rm backend pytest tests/test_warning_models.py -q`
Expected: PASS（4 个用例）

- [ ] **Step 5: Commit**

```bash
git add backend/apps/disaster/models.py backend/apps/disaster/migrations backend/tests/test_warning_models.py
git commit -m "feat(disaster): add versioned threshold, warning policy and assessment models"
```

---

### Task 6: 知识、LLM 与报告模型（含审计）

**Files:**
- Create: `backend/apps/knowledge/models.py`、`backend/apps/llm/models.py`、`backend/apps/report/models.py`、`backend/apps/audit/__init__.py`、`apps.py`、`models.py`、`migrations/__init__.py` 及各自生成的初始迁移
- Modify: `backend/config/settings/base.py`（INSTALLED_APPS 增加 `apps.audit`）
- Test: `backend/tests/test_reporting_models.py`

**Interfaces:**
- Consumes: `disaster.DisasterEvent`、`disaster.AnalysisSnapshot`、`disaster.WarningAssessment`、`common.models.UUIDModel/TimeStampedModel`
- Produces: `KnowledgeCard`（含 `review_status`）、`PromptTemplate`、`InterpretationReport`、`LLMInvocation`、`AuditLog`

- [ ] **Step 1: 写测试**

`backend/tests/test_reporting_models.py`：

```python
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction

from apps.audit.models import AuditLog
from apps.disaster.models import AnalysisSnapshot, DisasterEvent, Region, WarningAssessment
from apps.knowledge.models import KnowledgeCard
from apps.llm.models import LLMInvocation, PromptTemplate
from apps.report.models import InterpretationReport


def make_event_and_snapshot():
    region = Region.objects.create(name="吉隆县", code=f"r-{uuid.uuid4().hex[:6]}", level="county")
    event = DisasterEvent.objects.create(
        region=region,
        name="事件",
        event_time=datetime(2026, 8, 26, 10, 30, tzinfo=dt_timezone(timedelta(hours=8))),
        location=Point(85.53, 28.29, srid=4326),
    )
    snapshot = AnalysisSnapshot.objects.create(
        event=event,
        version=1,
        contract_version="1.0",
        algorithm_version="seed",
        config_hash="cfg",
        status="succeeded",
        is_active=True,
    )
    return event, snapshot


@pytest.mark.django_db
def test_knowledge_card_defaults_and_unique_code():
    card = KnowledgeCard.objects.create(category="action_plan", code="action_plan.l1", title="关注期", content="示例")
    assert card.review_status == "draft"
    assert card.is_active is True
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            KnowledgeCard.objects.create(category="action_plan", code="action_plan.l1", title="重复", content="x")


@pytest.mark.django_db
def test_prompt_template_active_unique():
    PromptTemplate.objects.create(key="report_interpretation", version=1, system_prompt="p", is_active=True)
    PromptTemplate.objects.create(key="report_interpretation", version=2, system_prompt="p", is_active=False)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            PromptTemplate.objects.create(key="report_interpretation", version=3, system_prompt="p", is_active=True)


@pytest.mark.django_db
def test_report_and_llm_invocation_relations():
    event, snapshot = make_event_and_snapshot()
    assessment = WarningAssessment.objects.create(
        snapshot=snapshot,
        policy_id=uuid.uuid4(),
        policy_version=1,
        threshold_digest="d1",
        computed_at=datetime(2026, 8, 26, 9, 0, tzinfo=dt_timezone(timedelta(hours=8))),
    )
    report = InterpretationReport.objects.create(
        event=event,
        snapshot=snapshot,
        warning_assessment=assessment,
        title="测试报告",
    )
    assert report.status == "queued"
    assert report.generated_by == "llm"
    assert report.sections == {}

    inv = LLMInvocation.objects.create(report=report, provider="mock", model_name="mock-1")
    assert inv.status == "succeeded"
    assert list(report.invocations.all()) == [inv]

    log = AuditLog.objects.create(action="warning_policy.activate", resource_type="warning_policy", detail={"from": 1, "to": 2})
    assert log.detail["to"] == 2
```

- [ ] **Step 2: 运行测试确认失败**

Run: `docker compose run --rm backend pytest tests/test_reporting_models.py -q`
Expected: FAIL（各模型无法导入）

- [ ] **Step 3: 实现模型**

`apps/knowledge/models.py` — `KnowledgeCard(UUIDModel, TimeStampedModel)`：
`category`（max_length=30）、`code`（max_length=80，unique=True）、`title`（max_length=200）、`content`（TextField）、`tags`（JSONField，default=list，blank）、`metric_keys`（JSONField，default=list，blank）、`version`（PositiveIntegerField，default=1）、`review_status`（max_length=20，default="draft"）、`is_active`（BooleanField，default=True）、`created_by`/`updated_by`（FK user，null，blank，SET_NULL）；索引：`fields=["category","is_active"]`、`GinIndex(fields=["tags"], name="knowledge_tags_gin")`、`GinIndex(fields=["metric_keys"], name="knowledge_metric_keys_gin")`（`from django.contrib.postgres.indexes import GinIndex`）。

`apps/llm/models.py`：
- `PromptTemplate(UUIDModel, TimeStampedModel)`：`key`（max_length=80）、`version`（PositiveIntegerField，default=1）、`description`（max_length=200，blank，default=""）、`system_prompt`（TextField）、`output_schema`（JSONField，default=dict）、`is_active`（BooleanField，default=True）、`created_by`/`updated_by`（FK user，null，blank，SET_NULL）；约束 `UniqueConstraint(fields=["key","version"], name="uniq_prompt_template_version")`、部分唯一 `UniqueConstraint(fields=["key"], condition=Q(is_active=True), name="uniq_active_prompt_template")`。
- `LLMInvocation(UUIDModel)`：`created_at`、`report`（FK `"report.InterpretationReport"`，null，blank，SET_NULL，related_name="invocations"`）、`provider`（max_length=50）、`model_name`（max_length=100）、`prompt_template_version`（max_length=100，blank，default=""）、`input_digest`（max_length=64，blank，default=""）、`request_meta`/`response_meta`（JSONField，default=dict，blank）、`prompt_tokens`/`completion_tokens`（PositiveIntegerField，default=0）、`latency_ms`（PositiveIntegerField，default=0）、`status`（max_length=20，default="succeeded"）、`error_message`（TextField，blank，default=""）；索引 `fields=["report"]`、`fields=["-created_at"]`。

`apps/report/models.py` — `InterpretationReport(UUIDModel, TimeStampedModel)`：
`event`（FK `"disaster.DisasterEvent"`，CASCADE，related_name="reports"`）、`snapshot`（FK `"disaster.AnalysisSnapshot"`，PROTECT，related_name="reports"`）、`warning_assessment`（FK `"disaster.WarningAssessment"`，null，blank，SET_NULL，related_name="reports"`）、`title`（max_length=200）、`status`（max_length=20，default="queued"）、`sections`（JSONField，default=dict，blank）、`model_name`（max_length=100，blank，default=""）、`prompt_template_version`（max_length=100，blank，default=""）、`generated_by`（max_length=20，default="llm"）、`input_digest`（max_length=64，blank，default=""）、`error_message`（TextField，blank，default=""）、`created_by`（FK user，null，blank，SET_NULL）、`completed_at`（DateTimeField，null，blank）；索引 `fields=["event","-created_at"]`、`fields=["snapshot"]`、`fields=["status"]`。

`apps/audit/models.py` — `AuditLog(UUIDModel)`：`created_at`、`actor`（FK user，null，blank，SET_NULL）、`action`（max_length=100）、`resource_type`（max_length=50）、`resource_id`（max_length=64，blank，default=""）、`detail`（JSONField，default=dict，blank）；索引 `fields=["resource_type","resource_id"]`、`fields=["-created_at"]`。

在 `config/settings/base.py` 的 `INSTALLED_APPS` 加入 `apps.audit`（其余三个 app 已在 Task 2 加入）。生成迁移：

```bash
docker compose run --rm backend python manage.py makemigrations knowledge llm report audit
```

- [ ] **Step 4: 运行测试确认通过**

Run: `docker compose run --rm backend pytest tests/test_reporting_models.py -q`
Expected: PASS（3 个用例）

- [ ] **Step 5: Commit**

```bash
git add backend/apps/knowledge backend/apps/llm backend/apps/report backend/apps/audit backend/config/settings/base.py backend/tests/test_reporting_models.py
git commit -m "feat(reporting): add knowledge, prompt, report, llm invocation and audit models"
```

---

### Task 7: 快照契约 Schema、Fixture 与校验服务

**Files:**
- Create: `contracts/snapshot.schema.json`、`contracts/fixtures/snapshot_v1_jilong.json`、`backend/apps/disaster/services/__init__.py`、`backend/apps/disaster/services/snapshot_contract.py`
- Test: `backend/tests/test_snapshot_contract.py`

**Interfaces:**
- Consumes: 无（独立契约资产）；`SNAPSHOT_CONTRACT_PATH` 环境变量（未设置时按 `repo_root/contracts/snapshot.schema.json`，容器内即 `/contracts/snapshot.schema.json`）
- Produces:
  - `SnapshotContractError(ValueError)`
  - `load_contract_schema() -> dict`
  - `validate_snapshot_payload(payload: dict) -> None`（校验失败抛 `SnapshotContractError`，消息含出错字段路径/字段名）
  - 契约 fixture 路径约定 `repository_root/contracts/fixtures/snapshot_v1_jilong.json`

- [ ] **Step 1: 写测试**

`backend/tests/test_snapshot_contract.py`：

```python
import copy
import json
from pathlib import Path

import pytest

from apps.disaster.services.snapshot_contract import (
    SnapshotContractError,
    load_contract_schema,
    validate_snapshot_payload,
)

FIXTURE = Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "snapshot_v1_jilong.json"


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_schema_is_draft_2020_12():
    schema = load_contract_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"


def test_fixture_validates_and_holds_reference_values():
    payload = load_fixture()
    validate_snapshot_payload(payload)
    assert payload["contract_version"] == "1.0"
    assert payload["meta"]["evaluation_time"] == "2026-08-26T09:00:00+08:00"
    assert payload["modules"]["trigger"]["soft_risk"]["value"] == pytest.approx(0.072635)


def test_missing_evaluation_time_rejected():
    payload = load_fixture()
    del payload["meta"]["evaluation_time"]
    with pytest.raises(SnapshotContractError) as exc:
        validate_snapshot_payload(payload)
    assert "evaluation_time" in str(exc.value)


def test_wrong_contract_version_rejected():
    payload = load_fixture()
    payload["contract_version"] = "0.9"
    with pytest.raises(SnapshotContractError) as exc:
        validate_snapshot_payload(payload)
    assert "contract_version" in str(exc.value)


def test_missing_simulation_module_rejected():
    payload = load_fixture()
    del payload["modules"]["simulation"]
    with pytest.raises(SnapshotContractError) as exc:
        validate_snapshot_payload(payload)
    assert "simulation" in str(exc.value)


def test_probability_series_type_enforced():
    payload = load_fixture()
    payload["modules"]["forecast"]["probability_series"] = "not-a-list"
    with pytest.raises(SnapshotContractError) as exc:
        validate_snapshot_payload(payload)
    assert "probability_series" in str(exc.value)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `docker compose run --rm backend pytest tests/test_snapshot_contract.py -q`
Expected: FAIL（契约文件与 `snapshot_contract` 模块不存在）

- [ ] **Step 3: 实现契约 Schema、Fixture 与校验函数**

`contracts/snapshot.schema.json`（Draft 2020-12）：
- `$schema`: `"https://json-schema.org/draft/2020-12/schema"`，`type: "object"`，顶层 `additionalProperties: false`
- `required`: `["contract_version", "event", "meta", "modules", "artifacts", "limitations"]`
- `contract_version`: `{"const": "1.0"}`
- `event`: 必填 `["id", "name", "event_time", "location", "gully"]`；`id/name/event_time` 为 string；`location`、`gully` 均 required `["lon", "lat"]` 且数值 number
- `meta`: 必填 `["algorithm_version", "config_hash", "evaluation_time", "data_until", "generated_at"]`，全部 string
- `modules`: 必填 `["signals", "trigger", "forecast", "simulation"]`
  - `signals`: 必填 `["items"]`；`items` 为 array，item 必填 `["key","display_name","plain_name","category","window","current_value","unit","direction","trend","rank","plain_meaning","evidence_ref"]`；`current_value` number，`rank` integer，其余 string
  - `trigger`: 必填 `["static","dynamic","branches","soft_risk"]`；`soft_risk` 必填 `["key","value","background_percentile"]`（value、background_percentile 为 number）；`static/dynamic/branches` 为 object
  - `forecast`: 必填 `["conditional_interval","probability_series","warning_threshold","spatial_envelope","limitations"]`；`conditional_interval` 必填 `["start","end"]`（string）；`probability_series` 为 array，item 必填 `["ts","value"]`（string/number）；`warning_threshold` number；`spatial_envelope` 必填 `["min_km","max_km"]`（number）；`limitations` array of string
  - `simulation`: 必填 `["tracks","scenario_params","sensitivity","limitations"]`；`tracks` 为 array（minItems 1），item 必填 `["name","runout_km","reach_confirmed"]`（string/number/boolean）；`scenario_params` array，item 必填 `["key","label","min","max","step","default","unit"]`（数值为 number）；`sensitivity` array of object；`limitations` array of string
- `artifacts`: array of object；`limitations`: array of string

`contracts/fixtures/snapshot_v1_jilong.json` 使用以下基准值（可补充未列出的可选字段，但下列值与键必须存在）：

```json
{
  "contract_version": "1.0",
  "event": {
    "id": "jilong-20260826",
    "name": "吉隆口岸 2026-08-26 链式灾害",
    "event_time": "2026-08-26T10:30:00+08:00",
    "location": {"lon": 85.53, "lat": 28.29},
    "gully": {"lon": 85.37778, "lat": 28.27972}
  },
  "meta": {
    "algorithm_version": "seed-fixture",
    "config_hash": "seed-fixture-v1",
    "evaluation_time": "2026-08-26T09:00:00+08:00",
    "data_until": "2026-08-26T09:00:00+08:00",
    "generated_at": "2026-08-26T09:00:00+08:00"
  },
  "modules": {
    "signals": {
      "items": [
        {
          "key": "precip_30d",
          "display_name": "30 d 累计降水",
          "plain_name": "前期降水",
          "category": "precip",
          "window": "30d",
          "current_value": 123.4,
          "unit": "mm",
          "direction": "high",
          "trend": "rising",
          "rank": 1,
          "plain_meaning": "近 30 天累计降水偏高",
          "evidence_ref": "modules.signals.items[0]"
        }
      ]
    },
    "trigger": {
      "static": {"susceptibility": 0.348, "terrain_threshold_met": false, "source_instability": 0.877},
      "dynamic": {"api_30d": 23.72, "pdd_7d": 35.98, "rain_72h": 0.0},
      "branches": {"rain_met": false, "melt_met": false, "gully_triggered": false},
      "soft_risk": {"key": "q_src", "value": 0.072635, "background_percentile": 80.2}
    },
    "forecast": {
      "conditional_interval": {
        "start": "2026-08-26T11:00:00+08:00",
        "end": "2026-08-31T05:00:00+08:00"
      },
      "probability_series": [
        {"ts": "2026-08-26T09:00:00+08:00", "value": 0.072635},
        {"ts": "2026-08-27T09:00:00+08:00", "value": 0.05}
      ],
      "warning_threshold": 0.2,
      "spatial_envelope": {"min_km": 7.02, "max_km": 42.19},
      "limitations": ["条件区间为模型条件分布，不是无条件置信区间"]
    },
    "simulation": {
      "tracks": [
        {"name": "conservative", "runout_km": 15.68, "reach_confirmed": false, "arrival_time_range": null},
        {"name": "fluidized", "runout_km": 20.73, "reach_confirmed": false, "arrival_time_range": null}
      ],
      "scenario_params": [
        {"key": "ew", "label": "河道掺水强度", "min": 0.0, "max": 0.0002, "step": 0.00005, "default": 0.0002, "unit": "m^-1"},
        {"key": "mu", "label": "摩擦系数", "min": 0.05, "max": 0.13, "step": 0.01, "default": 0.13, "unit": ""}
      ],
      "sensitivity": [
        {"ew": 0.0002, "mu": 0.05, "runout_km": 27.64, "reach_confirmed": true}
      ],
      "limitations": ["情景推演不等于预报"]
    }
  },
  "artifacts": [],
  "limitations": ["示例快照数据，由契约 fixture 生成，不是实际算法输出"]
}
```

`backend/apps/disaster/services/snapshot_contract.py`：

```python
import json
import os
from pathlib import Path

from jsonschema import Draft202012Validator


class SnapshotContractError(ValueError):
    pass


def _default_schema_path() -> Path:
    # backend/apps/disaster/services/snapshot_contract.py -> repo root is parents[4]
    return Path(__file__).resolve().parents[4] / "contracts" / "snapshot.schema.json"


def load_contract_schema() -> dict:
    path = Path(os.environ.get("SNAPSHOT_CONTRACT_PATH", str(_default_schema_path())))
    return json.loads(path.read_text(encoding="utf-8"))


def validate_snapshot_payload(payload: dict) -> None:
    schema = load_contract_schema()
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.absolute_path))
    if errors:
        err = errors[0]
        field = ".".join(str(p) for p in err.absolute_path) or "<root>"
        raise SnapshotContractError(f"{field}: {err.message}")
```

- [ ] **Step 4: 运行测试确认通过**

Run: `docker compose run --rm backend pytest tests/test_snapshot_contract.py -q`
Expected: PASS（6 个用例）

- [ ] **Step 5: Commit**

```bash
git add contracts/snapshot.schema.json contracts/fixtures/snapshot_v1_jilong.json backend/apps/disaster/services backend/tests/test_snapshot_contract.py
git commit -m "feat(contracts): add snapshot v1 schema, fixture and validator"
```

---

### Task 8: 种子数据管理命令与验收入口

**Files:**
- Create: `backend/apps/disaster/services/seed.py`、`backend/apps/disaster/management/__init__.py`、`commands/__init__.py`、`commands/seed_demo.py`
- Modify: `Makefile`（新增 `verify` 目标）
- Test: `backend/tests/test_seed_command.py`

**Interfaces:**
- Consumes: Task 4–7 的模型、`validate_snapshot_payload`、契约 fixture 文件、Task 3 的 `UserProfile`
- Produces:
  - `seed_demo_data(fixture_path: Path | None = None) -> dict[str, int]`（返回各实体计数）
  - 管理命令 `python manage.py seed_demo`（幂等）

- [ ] **Step 1: 写测试**

`backend/tests/test_seed_command.py`：

```python
from datetime import datetime

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.accounts.models import UserProfile
from apps.disaster.models import (
    AnalysisSnapshot,
    DataSource,
    Dataset,
    DisasterEvent,
    Region,
    ThresholdRule,
    WarningPolicy,
)
from apps.knowledge.models import KnowledgeCard
from apps.llm.models import PromptTemplate

User = get_user_model()

EXPECTED_CARD_CODES = {
    "glossary.q_src",
    "glossary.sus_g",
    "glossary.pdd_api",
    "threshold_rationale.default",
    "action_plan.l1",
    "action_plan.l2",
    "action_plan.l3",
}


@pytest.mark.django_db
def test_seed_demo_is_idempotent():
    call_command("seed_demo")
    counts_1 = {
        "events": DisasterEvent.objects.count(),
        "snapshots": AnalysisSnapshot.objects.count(),
        "rules": ThresholdRule.objects.count(),
        "policies": WarningPolicy.objects.count(),
        "cards": KnowledgeCard.objects.count(),
        "templates": PromptTemplate.objects.count(),
        "users": User.objects.filter(username__in=["admin", "expert", "officer"]).count(),
    }
    call_command("seed_demo")
    counts_2 = {
        "events": DisasterEvent.objects.count(),
        "snapshots": AnalysisSnapshot.objects.count(),
        "rules": ThresholdRule.objects.count(),
        "policies": WarningPolicy.objects.count(),
        "cards": KnowledgeCard.objects.count(),
        "templates": PromptTemplate.objects.count(),
        "users": User.objects.filter(username__in=["admin", "expert", "officer"]).count(),
    }
    assert counts_1 == counts_2
    assert counts_1 == {
        "events": 1,
        "snapshots": 1,
        "rules": 4,
        "policies": 1,
        "cards": 7,
        "templates": 1,
        "users": 3,
    }


@pytest.mark.django_db
def test_seed_values_and_roles():
    call_command("seed_demo")
    event = DisasterEvent.objects.get()
    assert event.disaster_type == "chain"
    assert event.location.x == pytest.approx(85.53)
    assert event.gully_location.y == pytest.approx(28.27972)

    snap = AnalysisSnapshot.objects.get(is_active=True)
    assert snap.version == 1
    assert snap.contract_version == "1.0"
    assert snap.evaluation_time == datetime.fromisoformat("2026-08-26T09:00:00+08:00")
    assert snap.payload["modules"]["trigger"]["soft_risk"]["value"] == pytest.approx(0.072635)

    roles = {p.user.username: p.role for p in UserProfile.objects.select_related("user")}
    assert roles == {"admin": "admin", "expert": "expert", "officer": "field_officer"}

    cards = KnowledgeCard.objects.all()
    assert {c.code for c in cards} == EXPECTED_CARD_CODES
    assert all(c.review_status == "draft" for c in cards)

    rule = ThresholdRule.objects.get(metric_key="q_src")
    assert rule.is_active is True
    assert {b["state"] for b in rule.bands} == {"normal", "watch", "alert"}

    policy = WarningPolicy.objects.get(is_active=True)
    assert [level["code"] for level in policy.levels] == ["attention", "alert", "emergency"]
    assert [level["level"] for level in policy.levels] == [1, 2, 3]


@pytest.mark.django_db
def test_seed_does_not_overwrite_edited_config_or_password():
    call_command("seed_demo")
    rule = ThresholdRule.objects.get(metric_key="q_src")
    rule.plain_name = "人工修改后的名字"
    rule.save(update_fields=["plain_name"])

    admin = User.objects.get(username="admin")
    admin.set_password("custom-pass-123")
    admin.save()

    call_command("seed_demo")
    rule.refresh_from_db()
    admin.refresh_from_db()
    assert rule.plain_name == "人工修改后的名字"
    assert admin.check_password("custom-pass-123")


@pytest.mark.django_db
def test_seed_does_not_duplicate_supporting_entities():
    call_command("seed_demo")
    assert Region.objects.count() == 1
    assert DataSource.objects.count() == 2
    assert Dataset.objects.count() == 2
```

- [ ] **Step 2: 运行测试确认失败**

Run: `docker compose run --rm backend pytest tests/test_seed_command.py -q`
Expected: FAIL（`seed_demo` 命令不存在）

- [ ] **Step 3: 实现种子服务与管理命令**

`apps/disaster/services/seed.py` 要求：
- 默认 fixture 路径：`Path(__file__).resolve().parents[4] / "contracts" / "fixtures" / "snapshot_v1_jilong.json"`（容器内即 `/contracts/fixtures/snapshot_v1_jilong.json`）
- 所有写入使用 `get_or_create`（缺失字段放在 `defaults`），**禁止用 `update_or_create` 覆盖人工修改**。
- 用户种子逻辑必须区分新建与已存在：`user, created = User.objects.get_or_create(username=..., defaults={"is_staff": role == "admin", "is_superuser": role == "admin"})`；仅当 `created` 时 `user.set_password(env_password); user.save()`，并显式写入该用户的 `UserProfile` 角色/展示名（因为 `post_save` 信号会先以默认 `field_officer` 自动建 profile，新建用户必须在此时把 profile 的 `role`/`display_name` 更新为种子目标值）；用户已存在时不改密码、不覆盖已有 profile 角色，仅在 profile 缺失时补建并设角色。
- 种子内容固定如下：
  - 用户：`admin`/`admin`（`display_name="管理员"`）、`expert`/`expert`（`"专家"`）、`officer`/`field_officer`（`"一线值班员"`）
  - 区域：`name="吉隆县"`、`code="jilong"`、`level="county"`
  - 事件：`name="吉隆口岸 2026-08-26 链式灾害"`、`disaster_type="chain"`、`chain_stages=["冰崩","碎屑流","泥石流","山洪"]`、`event_time=2026-08-26T10:30:00+08:00`、`location=Point(85.53,28.29)`、`gully_location=Point(85.37778,28.27972)`、`status="active"`
  - 数据来源：`("吉隆气象观测站", "in_situ", "竞赛附件（1）-（2）")`、`("遥感与地形数据", "remote_sensing", "竞赛附件（3）-（7）")`；对应数据集 2 条：`("逐时气象观测", category="met", format="csv", storage_uri="artifacts/seed/jilong/met.csv")`、`("DEM 地形", category="dem", format="tif", storage_uri="artifacts/seed/jilong/dem.tif")`
  - 阈值规则 4 条（`event_type="debris_flow"`、`version=1`、`is_active=True`）：

    | metric_key | display_name / plain_name | unit | thresholds（key,label,value） | bands（state,upper_bound,label） |
    |---|---|---|---|---|
    | `q_src` | 冰崩链触发风险 / 冰崩链风险信号 | `""` | watch 接近临界 0.080448；alert 超过临界 0.2 | normal <0.080448 正常；watch <0.2 接近临界；alert null 超过临界 |
    | `api_30d` | 前期蓄水指标 / 前期蓄水信号 | `mm` | watch 接近临界 18.45；alert 超过临界 23.06 | normal <18.45；watch <23.06；alert null |
    | `pdd_7d` | 融雪指标 / 融雪信号 | `°C·d` | watch 接近临界 29.78；alert 超过临界 37.23 | normal <29.78；watch <37.23；alert null |
    | `i_src` | 源区失稳指数 / 源区失稳信号 | `""` | watch 接近临界 0.9 | normal <0.9 正常；watch null 接近临界 |

    每条 `direction="higher_worse"`，`plain_meaning_template` 为“当前{plain_name}为 {value}{unit}，{state_label}。”；
  - 预警策略 1 条：`name="泥石流三级预警默认策略"`、`event_type="debris_flow"`、`version=1`、`is_active=True`、`policy_schema_version="1.0"`。
    `levels` 固定为：
    1. `{"level": 1, "code": "attention", "label": "关注", "conditions": {"op": "any_of", "conditions": [{"type": "ruler_state_at_least", "metric_key": "q_src", "state": "watch"}, {"type": "ruler_state_at_least", "metric_key": "i_src", "state": "watch"}, {"type": "ruler_state_at_least", "metric_key": "pdd_7d", "state": "watch"}]}, "actions": [{"text": "加密监测关键信号并核实数据", "priority": 1, "owner_hint": "值班员"}, {"text": "检查预案与通信畅通", "priority": 2, "owner_hint": "值班员"}]}`
    2. `{"level": 2, "code": "alert", "label": "警戒", "conditions": {"op": "any_of", "conditions": [{"type": "trigger_branch_met", "branch_key": "rain"}, {"type": "trigger_branch_met", "branch_key": "melt"}, {"type": "soft_risk_at_least", "metric_key": "q_src", "threshold": 0.2}]}, "actions": [{"text": "启动应急响应预案", "priority": 1, "owner_hint": "值班长"}, {"text": "通知责任人并限制风险区活动", "priority": 2, "owner_hint": "值班长"}]}`
    3. `{"level": 3, "code": "emergency", "label": "紧急", "conditions": {"op": "all_of", "conditions": [{"type": "soft_risk_at_least", "metric_key": "q_src", "threshold": 0.2}, {"type": "simulation_reach_confirmed", "target": "gully"}]}, "actions": [{"text": "立即组织疏散与封控", "priority": 1, "owner_hint": "指挥人员"}, {"text": "上报并联动救援", "priority": 2, "owner_hint": "指挥人员"}]}`
    `window_rules` 固定为：`{"L1": {"start": "first_condition_met", "end": "evaluation_time_plus_horizon", "horizon_h": 120}, "L2": {"start": "forecast_earliest_crossing_or_now", "end": "conditional_interval_end"}, "L3": {"start": "simulation_arrival_start", "end": "simulation_arrival_end"}}`
  - 知识卡片 7 条（均 `review_status="draft"`、`is_active=True`、`version=1`；`content` 依据参考 pipeline 的证据文档与设计纪律撰写，并包含“示例内容，待专家审核”提示）：
    `glossary.q_src`（metric_glossary，metric_keys=["q_src"]）、`glossary.sus_g`（metric_glossary，["sus_g"]）、`glossary.pdd_api`（metric_glossary，["api_30d","pdd_7d"]）、`threshold_rationale.default`（threshold_rationale，[]）、`action_plan.l1`/`action_plan.l2`/`action_plan.l3`（action_plan，[]）
  - 提示词模板 1 条：`key="report_interpretation"`、`version=1`、`is_active=True`、`description="态势解读与报告生成默认模板"`；`system_prompt` 必须包含约束句：“只能使用输入快照与预警评估中的数值”“不得编造阈值”“不得把条件区间称为 95% 置信区间”“不得声称预测了事件”“只输出符合 output_schema 的 JSON”；`output_schema` 为必填字段 `["summary","signal_interpretations","warning_explanation","action_recommendations","limitations","citations"]` 的对象 Schema。
  - 快照 1 条：读取 fixture JSON → `validate_snapshot_payload(payload)` → 以 `(event, version=1)` `get_or_create` 写入：`contract_version=payload["contract_version"]`、`algorithm_version=payload["meta"]["algorithm_version"]`、`config_hash=payload["meta"]["config_hash"]`、`status="succeeded"`、`payload=payload`、`summary={"max_level": 0, "headline": "示例快照，等待规则评估"}`、`is_active=True`、`evaluation_time/data_until/generated_at` 用 `django.utils.dateparse.parse_datetime` 解析。
- 返回计数：`{"regions": len(Region.objects.all()), ...}` 可按实体计数汇总；测试不直接断言返回值，只断言数据库计数。

`management/commands/seed_demo.py`：

```python
from django.core.management.base import BaseCommand
from apps.disaster.services.seed import seed_demo_data


class Command(BaseCommand):
    help = "幂等写入 CascDAI 演示种子数据"

    def handle(self, *args, **options):
        counts = seed_demo_data()
        self.stdout.write(self.style.SUCCESS(f"seed_demo done: {counts}"))
```

`Makefile` 增加：

```makefile
verify:
	docker compose run --rm backend python manage.py makemigrations --check --dry-run
	docker compose run --rm backend pytest -q
```

- [ ] **Step 4: 运行测试确认通过**

Run: `docker compose run --rm backend pytest tests/test_seed_command.py -q`
Expected: PASS（4 个用例）

- [ ] **Step 5: 全量验证**

Run: `make verify`
Expected:
- `makemigrations --check --dry-run` 输出 `No changes detected` 且退出码 0
- 全部测试通过（30+ 个用例）

Run: `docker compose run --rm backend python manage.py migrate && docker compose run --rm backend python manage.py seed_demo && docker compose run --rm backend python manage.py seed_demo`
Expected: 两次 `seed_demo` 均成功、无唯一约束错误

Run: `docker compose up -d backend` 后请求 `curl.exe http://localhost:8000/api/v1/health/`
Expected: 返回 `{"status":"ok","service":"cascdai-backend"}`

- [ ] **Step 6: Commit**

```bash
git add backend/apps/disaster/services/seed.py backend/apps/disaster/management Makefile backend/tests/test_seed_command.py
git commit -m "feat(seed): add idempotent demo seed command and verify target"
```

---

## Self-Review 摘要

- **Spec 覆盖**：本计划覆盖设计中的 compose 拓扑、四个既有 app + accounts/audit 基础模型、JWT 角色权限、统一错误/分页/trace_id、Celery 队列路由、PostGIS 迁移、快照契约 v1 与 fixture、种子数据（阈值规则/三级策略/知识卡片/提示词模板/示例快照）。ai-service 规则引擎、离线流水线、LLM 供应商调用、前端页面明确属于后续计划，不在本计划。
- **类型与命名一致性**：`AnalysisSnapshot.evaluation_time`、`contract_version`、`WarningPolicy.levels/window_rules`、`KnowledgeCard.review_status`、`PromptTemplate.key/version` 与设计文档一致；规则 DSL 类型名已回写到 [ai-service-design.md](../../../design/ai-service-design.md) §4.3。
- **Review Focus 映射**：契约漂移 → Task 7；激活唯一约束 → Task 4–6；认证角色边界 → Task 3；种子幂等不覆盖 → Task 8；PostGIS 迁移 → Task 4、Task 8 的 `make verify`。
