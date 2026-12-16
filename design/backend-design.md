# CascDAI 后端总体架构与业务编排设计

> 范围：系统总体架构、`backend`（Django + DRF + Celery）职责边界、跨服务数据流、LLM 编排与任务调度。
> 关联文档：[ai-service-design.md](./ai-service-design.md)、[database-design.md](./database-design.md)、[fronted-design.md](./fronted-design.md)。
> 设计深度：架构级，不展开字段级 DDL 与函数签名。

## 1. 定位与边界

CascDAI 面向泥石流链式灾害，打通 **多源异构数据接入 → 灾害算法 → LLM 解读** 的完整链路。首版聚焦吉隆 2026-08-26 链式灾害事件，但数据模型与接口按“事件 / 快照 / 规则版本”建模，后续可扩展其他事件与灾种。

核心原则：

1. **算法负责数值，LLM 只做解释**。所有数值、阈值、条件区间、置信度、敏感性均由确定性算法产出；LLM 只消费结构化结果，不接触原始观测序列与栅格。
2. **快照驱动**。每次算法运行生成一份不可变、可追溯的分析快照（snapshot），预警翻译、LLM 解读、报告生成均引用同一个快照 ID。
3. **预警翻译是确定性规则**。阈值标尺状态、三级预警、行动窗口由 `ai-service` 的规则引擎计算，LLM 不参与等级判定。
4. **面向一线人员呈现**。对外输出“信号—含义—行动”，专业统计量（分位数、q 值、SHAP/MIC 等）只作为可折叠的“专业依据”，不在主界面暴露。

`backend` 是整个系统的业务入口与编排中心：对外提供带鉴权的 REST API，对内调度离线任务、聚合 `ai-service` 读模型、组织 LLM 解读与报告生成；不做数值算法，也不直接实现预警规则。

## 2. 总体架构

### 2.1 架构路线与取舍

| 路线 | 内容 | 取舍 | 结论 |
|---|---|---|---|
| **A 快照驱动分层** | 离线 `data-platform` + `ml-platform` 产出标准化分析快照；`ai-service` 只读快照并执行确定性预警规则；`backend` 编排业务与 LLM 解读 | 边界清晰、报告可回指快照、LLM 无法编造临界值；多一层快照契约与发布流程 | **采用** |
| B 算法即服务 | 算法、预警、LLM 全部放入 `ai-service`，`backend` 仅 CRUD | 在线接口统一，但训练/离线计算/在线请求耦合，服务过重 | 不采用 |
| C 预计算轻封装 | 后端直接托管竞赛产物，LLM 预生成解读 | 出效果最快，但阈值不能随数据响应、无法情景试算与扩展，与骨架中 `data-platform`/`ml-platform` 定位冲突 | 不采用 |

### 2.2 分层视图

```
                 ┌──────────────────────────────┐
   浏览器 ──────▶│ Nginx（统一入口 / 静态 / 媒体）│
                 └───────┬──────────────┬───────┘
                         │ /api/v1      │ /media/（只读产物）
                         ▼              ▼
              ┌──────────────────────────────────┐
              │ backend（Django + DRF）            │
              │  disaster / knowledge / llm / report│
              └───┬──────────┬───────────┬───────┘
                  │          │           │ 内部 HTTP
                  ▼          ▼           ▼
          PostgreSQL    RabbitMQ      ai-service（FastAPI，仅内网）
          + PostGIS     + Redis       │ 只读快照 + 规则引擎
                  ▲          ▲           │
                  │          │           ▼
              Celery Worker（ingest / analysis / llm / report）
                  │
        ┌─────────┴──────────┐
        ▼                    ▼
  data-platform         ml-platform
  采集/清洗/入库        四类算法 → 分析快照 + 产物文件
```

- **请求链路**：前端只访问 `backend` 的 `/api/v1/*`；鉴权、权限、限流统一在 `backend` 完成。`backend` 需要读模型时在 Docker 内网调用 `ai-service`，`ai-service` 不通过 Nginx 暴露。
- **产物链路**：栅格、图件、报告导出等大文件写入共享数据卷，元数据入库；由 Nginx `/media/` 只读提供，不经过 Django 流式转发。
- **异步链路**：耗时操作（采集清洗、算法运行、LLM 生成、报告导出）一律走 Celery + RabbitMQ，前端通过任务状态接口轮询。

### 2.3 快速阅读一个事件的完整链路

1. 管理员创建事件（区域、事件时刻、坐标）并触发数据接入任务；
2. `ingest` 队列调用 `data-platform`，清洗多源数据并注册数据集（`dataset`）；
3. 专家触发分析任务，`analysis` 队列调用 `ml-platform`，产出 `analysis_snapshot` 与 `snapshot_artifact`；
4. `backend` 取最新可用快照，调用 `ai-service` 获取阈值标尺状态与三级预警/行动窗口，缓存为 `warning_assessment`；
5. 用户（或自动流程）请求解读报告，`llm` 队列组装“快照摘要 + 预警结果 + 知识卡片”调用 LLM，校验后落库 `interpretation_report`；
6. 前端按“态势总览 → 信号标尺 → 预警行动 → 链式推演 → 解读报告”展示；`report` 队列按需导出。

## 3. 服务与部署拓扑

单机 Docker Compose 部署，不使用 K8s。配置统一收敛到 `deploy/`。

| 服务 | 说明 | 备注 |
|---|---|---|
| `nginx` | 唯一入口，反代 `/api/`，托管前端静态与 `/media/` 只读产物 | 同域，避免跨域复杂度 |
| `frontend` | 构建产物由 Nginx 托管 | 开发期 Vite proxy |
| `backend-api` | Django + DRF API（ASGI/WSGI） | 对外唯一 API 入口 |
| `worker-backend` | Celery worker，消费 `llm`、`report` 及轻量任务 | 与 API 同镜像 |
| `worker-ml` | Celery worker，消费 `analysis`（携带 `ml-platform` 依赖） | 与数据/算法环境同镜像 |
| `worker-data` | Celery worker，消费 `ingest`（携带 `data-platform` 依赖） | 可合并部署，队列隔离 |
| `ai-service` | FastAPI 内部服务 | 不映射公网端口 |
| `postgres` | PostgreSQL + PostGIS | 业务数据 + 快照 JSONB + 几何字段 |
| `rabbitmq` | Celery broker | 队列见 §5 |
| `redis` | 读模型缓存、任务结果后端、限流计数 | 非事实数据源 |

持久化卷：`pgdata`、`rabbitmq`、`redis`、`artifacts`（原始/中间数据、快照产物、导出文件）。所有环境配置经 `.env` 注入，仓库只保留 `.env.example`。

### 3.1 离线侧接口约束（data-platform / ml-platform）

首版不新建独立 HTTP 服务，两个离线平台以 **Python 包 / CLI** 形式被 Celery 任务调用，保持“离线批处理入库”的定位：

| 平台 | 调用方 | 输入 | 输出 | 契约 |
|---|---|---|---|---|
| `data-platform` | `worker-data`（`ingest` 队列） | 数据源配置、原始文件/外部源参数、目标事件 | 标准化数据文件（写入 `artifacts/`）+ 数据集清单（名称、类别、格式、CRS、时空范围、校验和、质量摘要） | 以 JSON 清单作为交接契约；返回码 0 表示成功；登记为 `dataset` |
| `ml-platform` | `worker-ml`（`analysis` 队列） | 事件配置、已登记 `dataset` 引用、算法配置（版本化） | 快照 `payload`（符合 [ai-service-design.md](./ai-service-design.md) §2 契约）+ 产物文件清单 + `limitations` | 输出经契约校验后写入 `analysis_snapshot` 与 `snapshot_artifact`；返回码非 0 即任务失败 |

首版策略是**迁移而非重写**：将工作区 `MathorCup-pipeline-202610` 中已验证的四类算法（关联排序、触发评估、预报区间、链式仿真）封装为 `ml-platform` 的流水线入口，复用其原始数据与预处理产物作为种子数据，算法结论以该流水线既有输出为准；`data-platform` 首版只实现“登记已有清洗产物 + 基础质量检查”，在线拉取外部数据源留作后续扩展。

**地图图层产物约定**：`ml-platform` 直接输出带地理范围的 PNG 栅格帧（`kind=map_frame`，附 `bounds` 与时间元数据）和 GeoJSON 矢量层（`kind=geojson`），DEM 山影底图作为离线数据集预先渲染为 PNG/静态瓦片存入数据卷。首版**不引入瓦片服务器**，前端用 MapLibre 图片图层叠加；若后续帧数增大，再升级为 COG/瓦片服务。

### 3.2 运行环境与外部依赖

- **离线优先**：系统在无外网环境下必须可用。地图底图使用本地 DEM 山影产物；外部地图瓦片仅作可选配置。
- **LLM 供应商可选**：通过环境变量配置 OpenAI 兼容服务；未配置或调用失败时，报告降级为模板化确定性文案（`generated_by=template`），不阻断其他功能。
- **外部数据源可选**：`data-platform` 的外部拉取能力作为后续扩展，首版不依赖外部气象/遥感在线接口。
- **镜像构建**：依赖在构建期打包，运行期不假设可访问公共软件源。

## 4. 领域 App 职责

遵循骨架的四个领域 app，各领域异步任务定义在对应 `tasks.py`，由 Celery autodiscover 自动发现；Celery 配置统一放在 `backend/config/celery.py`，避免与 settings 循环依赖。

| App | 负责 | 不负责 |
|---|---|---|
| `apps.disaster` | 事件、区域、数据源/数据集、快照、阈值规则与预警策略、预警评估缓存、批处理任务；触发 `ingest`/`analysis` 任务 | 算法实现、LLM 调用 |
| `apps.knowledge` | 知识卡片：指标人话释义、阈值依据、三级行动预案、历史案例；供 LLM 受控引用与前端解释抽屉 | 向量检索问答（首版不做） |
| `apps.llm` | LLM 供应商客户端、提示词模板与版本、解读任务编排、输出校验、调用审计 | 数值计算、预警等级判定 |
| `apps.report` | 报告记录、章节结构、引用元数据、导出（Markdown/HTML/PDF）、报告模板 | 报告内容的事实计算 |
| `apps.accounts` | 用户扩展信息（角色、展示名、单位）、登录/刷新/当前用户接口 | 复杂组织架构与单点登录（后续扩展） |
| `apps.audit` | 配置与敏感操作审计日志 | 业务流水 |
| 共享层（如 `backend/common`） | 抽象模型、分页、统一响应/异常、角色权限基类、trace_id 中间件 | 业务领域逻辑 |

跨领域共享的只读数据通过服务层函数读取，不跨 app 直接写对方表。

### 4.1 关键业务规则

- **快照版本化**：同一事件每次算法运行产生新的 `version`；`is_active` 仅标记当前对外展示版本。历史快照与引用它的报告、预警评估永远保留，不覆盖不改写。
- **快照幂等**：以 `(event_id, algorithm_version, config_hash)` 判定重复运行；相同输入复用已有成功快照，除非显式指定强制重算。
- **预警评估可按需重算**：规则或阈值更新后产生新的策略版本，`warning_assessment` 以 `(snapshot_id, policy_version, threshold_digest)` 唯一；报告绑定评估结果对应的策略版本。
- **数据新鲜度与时间基准**：快照记录 `generated_at`、`evaluation_time`（评估基准时刻/as-of）与所依赖数据集的时间范围，前端展示“数据截至”与“评估时刻”。所有预警窗口、预测窗口、最早到达时刻均以 `evaluation_time` 为时间锚点，**不使用服务器当前时间**；这样同一份快照在历史事件回放与未来实时值班模式下语义一致。首版面向历史事件复盘（评估时刻随快照固化），值班模式仅需由调度器持续产生新快照，无需改接口。过期快照仍可查看，但必须带“数据可能已过期/历史回放”提示。
- **无数据兜底**：若某事件尚无成功快照，接口返回明确空状态而非 500；前端展示最近一次成功快照并标注陈旧。

## 5. 异步任务与消息队列

Broker 使用 RabbitMQ，结果后端与缓存使用 Redis。队列按资源特征隔离：

| 队列 | 生产者 | 消费者 | 典型任务 |
|---|---|---|---|
| `ingest` | disaster | `worker-data` | 拉取/清洗数据集、登记 `dataset`、计算质量摘要 |
| `analysis` | disaster | `worker-ml` | 四类算法运行、生成快照与产物、情景重仿真 |
| `llm` | llm | `worker-backend` | 组装上下文、调用 LLM、校验、生成/修订报告 |
| `report` | report | `worker-backend` | 报告导出 Markdown/HTML/PDF |
| `default` | 各 app | `worker-backend` | 轻量维护任务（清理、心跳、告警） |

任务规范：

- **幂等**：任务入队即携带 `idempotency_key`（如快照的 `event_id+algorithm_version+config_hash`、报告生成的 `snapshot_id+prompt_version`），重复投递不产生重复事实记录。
- **状态可追踪**：每次异步执行对应一条 `batch_job`，记录 `queued/running/succeeded/failed/cancelled`、进度、日志路径与错误摘要；API 返回 `job_id` 供前端轮询。
- **重试与死信**：瞬时错误（网络、依赖服务不可用）指数退避重试，上限 3 次；算法错误与校验失败不重试，直接失败并保留错误上下文；超过上限进入死信队列并记录审计，供管理员重放。
- **重任务隔离**：GIS/遥感/仿真等 CPU/内存密集任务只在 `analysis` 队列；LLM 网络等待任务在 `llm` 队列，避免互相拖慢。
- **超时**：按任务类型设置软/硬超时；超时任务标记失败并释放锁，不阻塞同事件后续任务。

## 6. LLM 编排设计

### 6.1 输入契约（只给结构化摘要）

`apps.llm` 组装“解读输入包”，严格不包含原始时间序列、栅格或未加工的数据表：

1. **快照摘要**：从 `analysis_snapshot.payload` 提取各模块的结论性字段（信号列表及人话标签、当前值/阈值/趋势、触发评估结论、预报区间与概率摘要、仿真双轨结论与敏感性结论）；
2. **预警评估结果**：当前三级预警等级、行动窗口、各标尺状态、规则版本；
3. **知识卡片**：按指标键与标签检索到的术语释义、阈值依据、对应等级的行动预案、历史案例；
4. **约束清单**：必须遵守的事实边界与措辞纪律（如“条件区间不得称为置信区间”“易发性不得称为概率”“不得声称预测了事件”）。

### 6.2 输出契约与防幻觉校验

LLM 输出固定 JSON 结构，包含：态势摘要、逐信号解读（对应快照信号 key）、预警与行动窗口说明、建议行动、局限性与不确定性说明、引用列表（快照字段路径 / 预警评估 ID / 知识卡片 ID）。

保存前执行确定性校验：

- **结构校验**：JSON Schema 校验，缺字段或类型不符即失败；
- **数值落地校验**：输出中出现的数值必须能在输入包白名单（快照/预警评估数值及其允许的舍入形式）中找到，否则剥离该句并重试一次；仍失败则降级；
- **引用校验**：引用必须指向真实存在的快照字段、评估记录或知识卡片；
- **禁用词校验**：命中“预测了事件”“95% 置信区间（指条件区间时）”等纪律禁语时拒绝入库。

校验失败处理：最多重试一次；仍不可用则**降级为模板化确定性文案**（由后端用规则和快照字段拼装），报告标注 `generated_by=template`，界面不隐藏该标注。知识卡片中标注为 `review_status=draft` 的示例内容必须带“示例内容，待专家审核”的固定提示，不得被包装成权威预案。

### 6.3 可追溯与审计

- 每次调用写入 `llm_invocation`：供应商、模型名、提示词模板版本、输入摘要哈希、token 用量、耗时、状态、错误摘要；
- `interpretation_report` 记录 `snapshot_id`、`warning_assessment_id`、`prompt_template_version`、`model_name`、`generated_by`；
- 提示词模板存库并版本化（`prompt_template`），启用版本与报告绑定，便于回溯“当时为什么这么写”。

### 6.4 供应商接入

通过可替换的 Provider 接口接入 OpenAI 兼容协议；配置项（base_url、api_key、model、超时、并发）全部来自环境变量。不在代码中写死具体模型名；切换模型不改变上层契约。

## 7. 对外 API 契约概览

统一前缀 `/api/v1`，JWT 鉴权（access + refresh），统一错误响应 `{code, message, detail, trace_id}`，列表接口统一分页（`page/page_size` 或游标，默认 20）。前端仅调用 `backend`。

| 资源 | 主要端点（概念级） | 说明 |
|---|---|---|
| 认证与用户 | `/auth/login`、`/auth/refresh`、`/users/me` | 登录、刷新、当前用户与角色 |
| 事件 | `/events`、`/events/{id}` | 事件 CRUD、事件列表 |
| 数据资产 | `/data-sources`、`/datasets` | 数据来源与已入库数据集 |
| 快照 | `/events/{id}/snapshots`、`/snapshots/{id}`、`/snapshots/{id}/activate` | 快照列表/详情/产物、切换展示版本（专家/管理员） |
| 分析任务 | `POST /events/{id}/analysis-jobs`、`GET /jobs/{id}` | 触发算法运行、轮询任务状态 |
| 态势读模型 | `/events/{id}/overview`、`/events/{id}/signals`、`/events/{id}/simulation` | 聚合 `ai-service` 读模型，带缓存 |
| 预警与行动 | `/events/{id}/warning`、`/events/{id}/warning/windows` | 当前预警等级、阈值标尺、行动窗口（通俗层 + 专业依据层） |
| 情景试算 | `POST /events/{id}/scenarios` | 轻量情景试算转发 `ai-service`；重仿真转 `analysis` 任务 |
| 报告 | `/events/{id}/reports`、`POST /events/{id}/reports`、`GET /reports/{id}`、`POST /reports/{id}/export` | 生成/查看/导出；生成与导出异步返回 `job_id` |
| 配置 | `/threshold-rules`、`/warning-policies`、`/prompt-templates` | 阈值标尺、预警策略、提示词模板版本管理（管理员） |
| 知识 | `/knowledge-cards` | 知识卡片维护（管理员/专家） |
| 预览 | `POST /warning-policies/{id}/preview` | 用当前快照试算策略效果，不落库 |

约定：

- 读模型接口返回 `snapshot_id`、`snapshot_version`、`policy_version`、`data_until`，保证前端能展示依据版本与数据截止时间；
- 写操作（触发任务、生成报告、修改配置）需幂等键或版本校验（`If-Match` / `expected_version`），防止并发覆盖；
- 长耗时接口返回 `202 + job_id`，不阻塞 HTTP 请求。

## 8. 权限模型

首版三类角色，挂在用户扩展信息上（`user_profile.role`），DRF 以权限类集中校验：

| 能力 | 一线人员 `field_officer` | 专家 `expert` | 管理员 `admin` |
|---|---|---|---|
| 查看态势/信号/预警/仿真/报告 | ✅ | ✅ | ✅ |
| 触发解读报告生成、导出 | ✅ | ✅ | ✅ |
| 情景试算 | ✅ | ✅ | ✅ |
| 触发数据接入/算法分析任务、切换展示快照 | ❌ | ✅ | ✅ |
| 维护知识卡片 | ❌ | ✅ | ✅ |
| 维护阈值规则、预警策略、提示词模板、用户 | ❌ | ❌ | ✅ |

所有配置类修改写审计日志（操作者、资源、前后差异摘要）。

## 9. 缓存与存储

- **Redis 读模型缓存**：`overview:{snapshot_id}`、`rulers:{snapshot_id}:{policy_version}`、`warning:{snapshot_id}:{policy_version}`，TTL 以秒级到分钟级控制；快照激活、策略/阈值版本切换时按快照失效，避免缓存击穿用互斥重建，空结果短 TTL 防穿透。
- **不做缓存的事实数据**：事件、快照列表、报告正文、任务状态直接读库。
- **产物存储**：`artifacts/{event_id}/{snapshot_version}/...`，数据库保存相对 URI 与 checksum；Nginx 只读挂载。写入使用“临时文件 + 原子改名”，失败不暴露半成品。
- **文件访问**：产物路径不含用户可控文件名片段，接口返回前校验归属事件权限。

## 10. 非功能与安全

- **安全**：DRF 序列化器做入参校验；ORM 参数化查询禁用字符串拼接 SQL；所有写接口校验对象归属与角色；`ai-service` 仅内网可达；LLM 密钥与数据库口令只从环境变量读取；登录限流与报告生成限流存 Redis；上传/路径参数白名单校验防路径穿越。
- **日志与可观测**：结构化日志带 `trace_id`（API → Celery → ai-service 透传）；任务日志落文件卷并在 `batch_job.log_uri` 可查；健康检查覆盖 API、Worker、`ai-service`、数据库、RabbitMQ、Redis。
- **可靠性**：数据库备份卷与定期备份脚本；快照与报告不可变，失败任务可重放；LLM 与 `ai-service` 故障均不阻断历史数据查看。
- **性能**：读模型热点走 Redis；大文件由 Nginx 直接服务；列表接口强制分页；重计算全部异步化。

## 11. 留给实现者的决策

- 具体 Django 版本、DRF、Celery、Redis 客户端版本与依赖清单；
- UUID 主键的具体实现、统一响应包装与分页风格细节；
- `ai-service` 调用客户端（超时、熔断、重试）的具体参数；
- 报告 PDF 导出的渲染库选型（HTML→PDF 或无头浏览器），以及中文字体打包方式；
- 日志落盘轮转与备份的具体运维脚本；
- 是否引入 `pgvector` 等向量能力（首版明确不需要）。
