# CascDAI 灾害链分析与推演平台

官网：[https://www.cascdai.tech/](https://www.cascdai.tech/)

CascDAI 面向吉隆口岸 2026 年 8 月 26 日灾害链历史复盘，串联气象关联、滑坡触发、到达时间与空间预测、链式演进仿真和解读报告，提供从数据处理到态势研判的一体化工作台。默认评估时刻为北京时间 09:00，论文事件时刻为 10:30，所有时间窗相对快照计算。

## 主要功能

- **态势总览**：展示事件、快照版本和关键信号，支持走势与阈值标尺切换。
- **预警与行动**：查看预警等级、行动窗口和对应依据。
- **链式推演**：支持流深播放、双轨对比和情景试算。
- **解读报告**：按事件生成报告，支持引用溯源和 PDF、Markdown、HTML 导出。
- **个人设置**：修改显示名和所属单位，配置报告使用的模型服务。

## 系统组成

| 目录 | 职责 |
| --- | --- |
| `frontend/` | Vue 3 + TypeScript 工作台，ECharts 与 MapLibre 可视化 |
| `backend/` | Django + DRF + JWT 业务入口，PostgreSQL 16 / PostGIS 存储，Celery + RabbitMQ 调度，Redis 缓存 |
| `ai-service/` | FastAPI 内网推理服务，计算标尺、行动窗口和快速情景 |
| `ml-platform/` | 离线生成快照，输出山影、流深 PNG 和 D8 沿程投影 |
| `data-platform/` | 数据校验与登记，内置吉隆清洗数据、标定表和对照结果 |
| `deploy/` | Docker、Compose 与 Nginx 配置 |

Celery 通过 RabbitMQ 投递任务，接入、算法和报告三类任务由独立 worker 处理。报告支持 OpenAI、DeepSeek 或平台兼容服务，未配置模型时使用本地模板生成。

## 快速启动

需要 Python 3.10+、Docker Compose V2 和 Linux 容器。

```powershell
python scripts/init_dev.py
docker compose build backend nginx
docker compose up -d --wait
docker compose exec -T backend python manage.py seed_demo
Invoke-RestMethod http://127.0.0.1:8000/api/v1/healthz
```

打开 [CascDAI 工作台](http://127.0.0.1:8000/) 登录。演示账号为 `officer`、`expert`、`admin`，密码取自 `.env` 中的 `SEED_OFFICER_PASSWORD`、`SEED_EXPERT_PASSWORD`、`SEED_ADMIN_PASSWORD`。

Nginx 默认监听 8000 端口（可通过 `API_PORT` 修改），提供前端静态资源，并将 `/api/`、`/media/`、`/healthz` 转发到后端。更新前端时执行：

```powershell
docker compose up -d --build --no-deps nginx
```

## 本地轻量开发

使用 Python 3.12 或 3.13，未设置服务环境变量时采用 SQLite、进程内规则和同步 Celery 任务，适合调试。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e './backend[dev]' -e ./ai-service -e ./ml-platform -e ./data-platform
.venv/Scripts/python.exe scripts/init_dev.py
Get-Content .env | Where-Object { $_ -match '^SEED_(OFFICER|EXPERT|ADMIN)_PASSWORD=' } | ForEach-Object {
    $name, $value = $_ -split '=', 2
    Set-Item -Path "Env:$name" -Value $value
}
.venv/Scripts/python.exe backend/manage.py migrate
.venv/Scripts/python.exe backend/manage.py seed_demo
.venv/Scripts/python.exe backend/manage.py runserver 127.0.0.1:8000
```

前端使用 Node.js 22.12+，另开终端启动：

```powershell
Set-Location frontend
npm ci
npm run dev
```

访问 [前端开发服务](http://127.0.0.1:5173/)，Vite 会将 `/api` 和 `/media` 代理到 8000 端口。

## 数据与算法

`data-platform/gyirong` 内置 16 个清洗文件、标定表和对照结果，运行服务无需访问论文原路径。

| 模块 | 内容 |
| --- | --- |
| Q1 气象关联 | 9 个特征、5 个窗口，计算双侧经验超越、BH 校正、500 次三日分块重采样和 Spearman 冗余筛选 |
| Q2 触发判据 | 复用静态地形、物源、连通与易发性标定，基于小时降水和温度重算降雨过程、I–D 线、API、PDD、联合阈值与源区软风险 |
| Q3 时间与空间 | 41 次发布的条件首达分布，结合 2 万次 Rickenmann 模拟给出到达区间和双端包络 |
| Q4 链式仿真 | 竞赛双轨、六帧流深和 50 组敏感性实验，重仿真调用二维 Voellmy 有限体积求解器 |

当前版本接入吉隆离线案例，可创建其他事件并在无快照时展示空状态。新增案例需补充受控数据清单、事件参数和对应离线适配器。

## 个人模型设置

登录后可在侧栏“个人设置”中修改显示名、所属单位和报告模型。OpenAI、DeepSeek 可直接选择；平台服务需管理员先配置 HTTPS 的 `LLM_BASE_URL`。填写模型名和个人 API Key 后保存，每个账号保留一套配置，密钥加密入库。生成报告时，事件摘要和相关知识卡片会发送到所选服务。未配置模型或调用失败时使用本地模板。

## 部署

在仓库根目录运行 `python package_deploy.py`（Windows 可双击 `package_deploy.cmd`）生成 `deploy.zip`，上传服务器后按 [生产包部署说明](docs/deploy-package.md) 完成单机部署。已有 PostgreSQL、Redis 和 RabbitMQ 的环境参考 [预发与生产部署](docs/deployment.md)。

## 验证与运维

```powershell
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T -e DJANGO_SETTINGS_MODULE=config.settings.test backend python -m pytest -q
docker compose exec -T -e CASC_URL=http://nginx backend python /srv/scripts/smoke.py
docker compose logs -f backend worker worker-data worker-ml ai-service
docker compose down
```

## 文档

- [接口说明](docs/backend-api.md)
- [前端说明](frontend/README.md)
- [生产包部署说明](docs/deploy-package.md)
- [预发与生产部署](docs/deployment.md)
- [快照 JSON Schema](contracts/snapshot.schema.json)
