# CascDAI 灾害链分析与推演平台

平台用于吉隆口岸 2026 年 8 月 26 日灾害链历史复盘。默认评估时刻为北京时间 09:00，论文事件时刻为 10:30。所有时间窗相对快照计算。**预警等级和责任提示仅供演示，尚未经业务专家审核，不能用于实时值班或发布预警。**

## 启动

在仓库根目录运行以下 PowerShell 命令。需要支持 `include` 的 Docker Compose V2 和 Linux 容器。首次构建需要下载镜像和依赖，运行期无需外网。

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose build backend nginx
docker compose up -d
docker compose exec -T backend python manage.py seed_demo
Invoke-RestMethod http://127.0.0.1:8000/api/v1/healthz
```

打开 [CascDAI 工作台](http://127.0.0.1:8000/) 登录。先在态势总览核对事件、版本和评估时刻，点击关键信号查看标尺与走势，或进入预警与行动查看窗口和依据。链式推演支持播放流深、对比双轨和试算情景。解读报告支持生成、溯源和导出。

Nginx 是唯一对宿主机开放的入口，默认监听本机 8000 端口，可用 `API_PORT` 修改。它提供前端静态文件，并把 `/api/`、`/media/` 和 `/healthz` 转发给后端。健康检查返回数据库、缓存、推理服务、消息代理和工作进程的状态。仅更新前端时，在后端已运行的前提下执行 `docker compose up -d --build --no-deps nginx`。

演示账号为 `officer`、`expert` 和 `admin`，密码分别取自 `.env` 的 `SEED_OFFICER_PASSWORD`、`SEED_EXPERT_PASSWORD`、`SEED_ADMIN_PASSWORD`。重复运行种子命令不会重置已有账号密码或覆盖已编辑的阈值。开发模式下，若签名密钥为空或为旧的默认占位值，会在数据卷中生成私有随机密钥。对外部署前请更换演示口令，设置独立的 `DJANGO_SECRET_KEY`、允许的主机名、HTTPS 和最小权限数据库账号。仓库提供本地开发部署配置。

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$body = @{username='officer';password='dev-officer-pass'} | ConvertTo-Json
$tokens = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -ContentType 'application/json' -Body $body
$headers = @{Authorization="Bearer $($tokens.access)"}
$event = (Invoke-RestMethod -Headers $headers "$base/events").results[0]
$root = "$base/events/$($event.id)"
(Invoke-RestMethod -Headers $headers "$root/warning").plain
$job = Invoke-RestMethod -Method Post -Headers $headers -Uri "$root/reports" -ContentType 'application/json' -Body '{}'
Invoke-RestMethod -Headers $headers "$base/jobs/$($job.job_id)"
```

以上示例使用开发默认密码。完整路由、返回值、情景参数、历史版本与任务轮询见 [接口说明](docs/backend-api.md)。快照的 [JSON Schema](contracts/snapshot.schema.json) 与 [Pydantic 模型](ai-service/casc_ai/schema.py) 同步校验。

## 数据与算法

`data-platform/gyirong` 附带 16 个清洗文件、标定表和对照结果，约 1.2 MiB。来源为论文目录的 `code`、`results` 与参考流水线的 `data/processed`。运行服务无需访问论文原路径。后端镜像不包含原始论文、附件或前端，网页由独立的 Nginx 镜像提供。

| 模块 | 运行时计算与复用范围 | 回归基准 |
| --- | --- | --- |
| Q1 气象关联 | 从 9 个特征、5 个窗口复算双侧经验超越、BH 校正、500 次三日分块重采样及 Spearman 冗余筛选 | 前五为累计降水、感热通量、整体理查森数、风速、潜热通量 |
| Q2 触发 | 复用论文静态地形、物源、连通与易发性标定。用小时降水和温度重算降雨过程、I–D 线、API、PDD、联合阈值及源区软风险 | API 23.72 ≥ 23.06 mm，PDD 35.98 < 37.23 ℃·d，沟谷硬触发为 0，源区软风险约 0.0726 |
| Q3 时间与空间 | 41 次发布，每次从背景年抽 30 段天气，计算条件首达分布。空间下端采用历史坡降分位，上端使用 2 万次 Rickenmann 模拟 | 24 h 条件概率约 0.2450，条件区间 8 月 26 日 11:00 至 8 月 31 日 05:00，双端包络约 7.02–42.19 km |
| Q4 链式仿真 | 常规分析使用竞赛双轨、六帧流深和 50 组敏感性实验。重仿真调用原二维 Voellmy 有限体积求解器，保留保守轨，重算流态化轨 | 参考轨约 15.68 和 20.73 km，均未达到口岸沿程 22.88 km |

论文的时间分布以窗口内首达为条件。有效集合成员约 1.53，41 次发布有 40 次超过演示预警线，区间宽 114 小时。高覆盖率不能证明模型准确预报了事件。空间包络含跨机制外推，不能据此确认口岸可达。Q2 按源区像元高程校正，Q3 复用竞赛供体计算的下载温度口径。

此版本仅为吉隆案例接入离线分析。支持创建其他事件及无快照空状态，拒绝把吉隆数据用于不匹配的时空配置。没有自动在线采集、重新训练地形随机森林或运行整套留年回测。复用的资料包括静态模型结果、回测覆盖率和历史坡降分位。新增案例需增加受控数据清单、事件参数及对应离线适配器。

## 服务分工

- [frontend/](frontend/README.md) 提供 Vue 3 和 TypeScript 工作台。通过同源 API 读取快照，并鉴权加载本地山影、流深和轨迹，无需外部地图服务。
- `backend/` 提供 Django、DRF 和 JWT 业务入口。PostgreSQL 保存事实和配置。PostGIS 从经纬度及 GeoJSON 生成 EPSG:4326 几何列，建立 GiST 索引。正式快照、产物、评估和报告有数据库层更新及删除保护。
- `data-platform/casc_data/` 校验固定清单并按内容校验和登记数据。原始时序保留在卷内。文件通过临时文件和原子改名发布。
- `ml-platform/casc_ml/` 离线计算快照。地图包含投影到 WGS84 的山影、带时间戳和范围的流深 PNG 及 D8 沿程投影 GeoJSON。
- `ai-service/casc_ai/` 是内网 FastAPI 服务。用 Django ORM 只读数据库映射，按指定快照和配置版本计算标尺、行动窗口、快速情景。没有外网路由。
- Celery 通过 RabbitMQ 投递，三个 worker 分别处理接入、算法和报告类任务。Redis 用于缓存、限流和任务结果。任务事实保存在数据库，Beat 检查超时任务。
- 可选 OpenAI 兼容服务通过 `LLM_BASE_URL`（含服务端所需的版本前缀）、`LLM_API_KEY`、`LLM_MODEL`、`LLM_TIMEOUT` 和 `LLM_CONCURRENCY` 配置。仅传递结构化摘要和相关知识卡片，校验字段、数值、引用与措辞，禁止改写行动和等级。未配置、调用失败或两次校验失败时使用确定性模板，保留生成方式及调用审计。

## 验证及运维

```powershell
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T -e DJANGO_SETTINGS_MODULE=config.settings.test backend python -m pytest -q
docker compose exec -T -e CASC_URL=http://nginx backend python /srv/scripts/smoke.py
docker compose logs -f backend worker worker-data worker-ml ai-service
docker compose down
```

测试使用单独测试库。HTTP 联调脚本依赖默认演示策略，会写入演示任务、报告和文件。增加 `-e CHECK_HEAVY=1` 可通过真实队列验证完整重仿真，可能耗时数分钟。若配置了模型，该脚本会触发报告生成。停止服务保留数据卷。可从项目根目录使用 POSIX shell 运行 `sh scripts/backup.sh`，同时保存数据库逻辑备份、产物卷和校验清单，备份含敏感数据，需限制访问。

## 本地轻量开发

Python 3.12 或 3.13，无服务环境变量时使用 SQLite、进程内规则和 Celery 同步执行。此方式方便调试，重型任务会等待执行完成。Docker 环境单独读取 `.env`。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e './backend[dev]' -e ./ai-service -e ./ml-platform -e ./data-platform
.venv/Scripts/python.exe backend/manage.py migrate
.venv/Scripts/python.exe backend/manage.py seed_demo
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe backend/manage.py runserver 127.0.0.1:8000
```

本地 Django 只提供 API。保留上面的服务，在另一个 PowerShell 窗口从项目根目录启动网页。已有 Compose 服务时也可以直接用它作为开发代理的目标。

```powershell
Set-Location frontend
npm ci
npm run dev
```

访问 [前端开发服务](http://127.0.0.1:5173/)。前端使用 Node.js 22.12+，测试与代理设置见 [前端说明](frontend/README.md)。

重建清洗案例包为可选步骤。另需安装 `pyproj` 和 `numba`，运行 `python scripts/prepare/gyirong.py <参考流水线根目录> <论文根目录>`。此操作会更新仓库下的案例文件，随后需重建镜像并重新登记数据。修改契约后可运行 `python ai-service/casc_ai/schema.py` 生成 JSON Schema。
