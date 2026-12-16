# CascDAI 数据模型与存储设计

> 范围：PostgreSQL（+ PostGIS）核心表结构、关系与索引、JSONB 载荷治理、Redis 缓存键、文件产物存储与数据生命周期。
> 关联文档：[backend-design.md](./backend-design.md)、[ai-service-design.md](./ai-service-design.md)、[fronted-design.md](./fronted-design.md)。
> 设计深度：架构级，描述实体、职责、关键字段与约束；具体 DDL 由 Django ORM migration 生成。

## 1. 建模原则

1. **事实与配置分离**：事件、数据集、快照、报告是事实记录（append-only、不可变）；阈值规则、预警策略、提示词模板、知识卡片是配置（版本化、可切换生效版本）。
2. **快照是不可变事实**：算法每次运行产生新快照，不修改旧快照；预警评估与报告都绑定到具体快照版本，保证任何结论可回溯。
3. **结构化给业务，JSONB 给契约载荷**：可查询、可关联、有约束的字段用关系列；随算法演进的结构化结论（快照模块载荷、行动窗口明细、报告章节）用带 `contract_version` 的 JSONB 存储。
4. **大文件不入库**：栅格、图件、导出文件落共享数据卷，数据库只存 URI、类型、校验和与元数据；由 Nginx 只读提供。
5. **统一约定**：表名 `snake_case` 复数；主键 UUID；时间统一 `timestamptz`；所有表含 `created_at`/`updated_at`（事实表可仅 `created_at`）；使用 Django ORM migrations 管理变更。
6. **空间字段**：启用 PostGIS；事件点位、区域边界、影响范围用 `geometry`（WGS84 / EPSG:4326），栅格与算法计算网格不入库。

## 2. 实体关系总览

```
region 1──n disaster_event
disaster_event 1──n analysis_snapshot
disaster_event 1──n interpretation_report
analysis_snapshot 1──n snapshot_artifact
analysis_snapshot 1──n warning_assessment
analysis_snapshot 1──n interpretation_report
warning_assessment 1──n interpretation_report

data_source 1──n dataset
dataset n──n analysis_snapshot        (经 batch_job 记录依赖，不建物理中间表)

warning_policy 1──n warning_assessment (按策略版本)
threshold_rule (独立版本化，被 ruler / assessment 引用)
knowledge_card (独立标签与指标键，被 prompt / 报告引用)

prompt_template 1──n interpretation_report
interpretation_report 1──n llm_invocation

user (Django auth) 1──1 user_profile
```

`batch_job` 作为所有异步任务的统一账本，经多态引用 `target_type + target_id` 指向数据集、快照、报告等对象，不建立外键约束。

## 3. 表设计

### 3.1 用户与区域

**`user_profile`**（用户扩展）

| 字段 | 类型 | 说明 |
|---|---|---|
| `user_id` | FK → auth_user（1:1） | 主键兼外键 |
| `role` | varchar | `field_officer` / `expert` / `admin` |
| `display_name` | varchar | 展示名 |
| `org` | varchar | 所属单位 |
| `created_at` / `updated_at` | timestamptz | |

**`region`**（行政/流域区域）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `parent_id` | uuid FK self | 可选层级 |
| `name` / `code` | varchar | 区域名、行政区划码或自定义编码 |
| `level` | varchar | 省/市/县/流域等 |
| `boundary` | geometry(MultiPolygon,4326) | 边界，可空 |
| `created_at` / `updated_at` | timestamptz | |

### 3.2 事件与数据资产

**`disaster_event`**（灾害事件）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `region_id` | uuid FK → region | |
| `name` | varchar | 事件名称，如“吉隆口岸 2026-08-26 链式灾害” |
| `disaster_type` | varchar | `debris_flow` / `chain` 等 |
| `chain_stages` | jsonb | 链式阶段标签（如冰崩、碎屑流、泥石流、山洪） |
| `event_time` | timestamptz | 事件时刻 |
| `location` | geometry(Point,4326) | 灾害位置 |
| `gully_location` | geometry(Point,4326) nullable | 承灾体/口岸位置（可选） |
| `status` | varchar | `draft` / `active` / `archived` |
| `description` | text | |
| `created_at` / `updated_at` | timestamptz | |

索引：`(status)`、`(region_id)`、`(event_time desc)`；`location` 建 GiST 索引。

**`data_source`**（数据来源）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `name` / `source_type` | varchar | 如“吉隆气象观测站 / in_situ”“ERA5 / reanalysis”“Sentinel-1 / remote_sensing” |
| `provider` | varchar | 提供方 |
| `description` | text | |
| `config` | jsonb | 覆盖范围、连接参数引用（不放明文密钥） |
| `is_active` | boolean | |
| `created_at` / `updated_at` | timestamptz | |

**`dataset`**（已入库数据集）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `source_id` | uuid FK → data_source | |
| `name` | varchar | 数据集名 |
| `category` | varchar | `met` / `radm` / `soil` / `flux` / `dem` / `glacier` / `landcover` / `historical` / `reanalysis` / `precip` / `sar` 等 |
| `format` | varchar | `csv` / `tif` / `shp` / `nc` / `json` |
| `crs` | varchar | 坐标系 |
| `temporal_start` / `temporal_end` | timestamptz nullable | 覆盖时间范围 |
| `spatial_extent` | geometry(Polygon,4326) nullable | 覆盖空间范围 |
| `storage_uri` | text | 数据卷相对路径 |
| `checksum` / `size_bytes` | varchar / bigint | 完整性与体量 |
| `quality_summary` | jsonb | 缺失率、异常点数、清洗审计摘要 |
| `metadata` | jsonb | 列说明、单位、版本等扩展元数据 |
| `status` | varchar | `registering` / `ready` / `failed` / `archived` |
| `ingested_at` / `created_at` / `updated_at` | timestamptz | |

索引：`(source_id)`、`(category)`、`(status)`；`storage_uri` 不建唯一约束（允许多版本同路径引用时由校验保证）。

### 3.3 快照与任务

**`analysis_snapshot`**（分析快照，核心表）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `event_id` | uuid FK → disaster_event | |
| `version` | integer | 事件内递增版本号 |
| `contract_version` | varchar | 快照契约版本，如 `1.0` |
| `algorithm_version` | varchar | 算法包版本 |
| `config_hash` | varchar | 算法配置摘要，用于幂等 |
| `status` | varchar | `pending` / `running` / `succeeded` / `failed` / `archived` |
| `payload` | jsonb | 快照主体（见 [ai-service-design.md](./ai-service-design.md) §2） |
| `summary` | jsonb | 便于列表/总览的摘要投影（最高风险、关键指标等） |
| `is_active` | boolean | 当前对外展示版本，同一事件至多一个 true |
| `evaluation_time` | timestamptz | 评估基准时刻（as-of），所有预警窗口与预报时间锚点 |
| `data_until` | timestamptz | 所用数据截止时间 |
| `generated_at` | timestamptz nullable | 算法完成时间 |
| `created_by` | uuid FK → auth_user nullable | 触发人 |
| `created_at` / `updated_at` | timestamptz | |

约束与索引：
- `UNIQUE (event_id, version)`；
- 部分唯一索引：`UNIQUE (event_id) WHERE is_active`（同一事件仅一个激活版本）；
- `(event_id, status, generated_at desc)` 支撑“最新成功快照”查询；
- `(event_id, algorithm_version, config_hash)` 普通索引支撑幂等查重（成功快照命中即复用）。

**`snapshot_artifact`**（快照产物）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `snapshot_id` | uuid FK → analysis_snapshot（on delete cascade 仅用于清理草稿，正常不删） | |
| `kind` | varchar | `raster` / `figure` / `table` / `map_frame` / `geojson` 等；`map_frame` 为带 `bounds` 与时间元数据的 PNG 栅格帧 |
| `name` | varchar | 产物名 |
| `format` | varchar | `tif` / `png` / `csv` / `geojson` |
| `storage_uri` | text | 数据卷相对路径 |
| `bounds` | jsonb nullable | 地理范围 `[minx,miny,maxx,maxy]` |
| `metadata` | jsonb | 图层说明、时间戳索引等 |
| `size_bytes` | bigint | |
| `created_at` | timestamptz | |

索引：`(snapshot_id, kind)`。

**`batch_job`**（异步任务账本）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `job_type` | varchar | `ingest` / `analysis` / `simulation` / `llm_report` / `report_export` |
| `queue` | varchar | 对应 Celery 队列 |
| `target_type` / `target_id` | varchar / uuid | 多态指向 dataset / snapshot / report 等 |
| `status` | varchar | `queued` / `running` / `succeeded` / `failed` / `cancelled` |
| `progress` | smallint | 0–100 |
| `idempotency_key` | varchar unique nullable | 幂等键 |
| `params` | jsonb | 任务入参（脱敏） |
| `result` | jsonb nullable | 任务结果摘要（如生成的 snapshot_id / report_id） |
| `log_uri` | text nullable | 任务日志文件 |
| `error_message` | text nullable | 失败摘要 |
| `created_by` | uuid FK nullable | |
| `started_at` / `finished_at` / `created_at` | timestamptz | |

索引：`(job_type, status)`、`(target_type, target_id)`、`(created_at desc)`。

### 3.4 阈值、预警与评估

**`threshold_rule`**（阈值标尺定义，配置，版本化）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `event_type` | varchar | 适用灾种/事件类型，如 `debris_flow` |
| `metric_key` | varchar | 与快照信号键对齐，如 `precip_30d`、`pdd_7d`、`api_30d`、`q_src` |
| `display_name` / `plain_name` | varchar | 专业名与一线人话名 |
| `unit` | varchar | 单位 |
| `direction` | varchar | `higher_worse` / `lower_worse` |
| `bands` | jsonb | 分档定义：每档 `state`、边界值、标签（正常/关注/警戒/紧急） |
| `thresholds` | jsonb | 面向展示的临界值列表（值、标签、含义、来源说明） |
| `plain_meaning_template` | text | 通俗解释模板（可含当前值占位） |
| `version` | integer | 版本号 |
| `is_active` | boolean | 当前生效版本 |
| `updated_by` | uuid FK | |
| `created_at` / `updated_at` | timestamptz | |

约束：`UNIQUE (event_type, metric_key, version)`；部分唯一索引 `UNIQUE (event_type, metric_key) WHERE is_active`。阈值数值来自配置种子（可参考竞赛参数），不在代码中硬编码。

**`warning_policy`**（三级预警与行动窗口策略，配置，版本化）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `event_type` | varchar | |
| `name` | varchar | 策略名 |
| `version` | integer | |
| `policy_schema_version` | varchar | 条件 DSL 版本 |
| `levels` | jsonb | 三级定义：等级、code、标签、颜色语义、条件表达式、行动条目 |
| `window_rules` | jsonb | 各等级行动窗口推导规则（时间锚点、范围、文案模板） |
| `is_active` | boolean | |
| `updated_by` | uuid FK | |
| `created_at` / `updated_at` | timestamptz | |

约束：`UNIQUE (event_type, version)`；部分唯一索引 `UNIQUE (event_type) WHERE is_active`。

**`warning_assessment`**（预警评估结果，事实，可重算）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `snapshot_id` | uuid FK → analysis_snapshot | |
| `policy_id` / `policy_version` | uuid FK / integer | 使用的策略版本 |
| `threshold_digest` | varchar | 本次评估使用的全部阈值规则版本摘要 |
| `max_level` | smallint | 0–3（0 表示无预警） |
| `state` | varchar | `normal` / `attention` / `alert` / `emergency` 等映射状态 |
| `windows` | jsonb | 各等级行动窗口、命中规则、输入值 |
| `ruler_states` | jsonb | 各标尺状态快照（供缓存与报告引用） |
| `plain_summary` | text | 一句话态势摘要（确定性生成，非 LLM） |
| `computed_at` | timestamptz | |
| `created_at` | timestamptz | |

约束与索引：`UNIQUE (snapshot_id, policy_version, threshold_digest)`；`(snapshot_id, computed_at desc)`；不强制外键到 `warning_policy` 的物理版本行以保证策略升级后旧评估仍可读，策略版本号以字段记录。

### 3.5 知识与报告

**`knowledge_card`**（知识卡片，供 LLM 引用与前端解释）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `category` | varchar | `metric_glossary` / `threshold_rationale` / `action_plan` / `historical_case` |
| `code` | varchar unique | 稳定编码，如 `glossary.q_src` |
| `title` / `content` | varchar / text | 标题与正文 |
| `tags` | jsonb | 标签数组 |
| `metric_keys` | jsonb | 关联指标键数组，用于精准检索 |
| `version` | integer | |
| `review_status` | varchar | `draft`（示例/待专家审核）/ `reviewed`（已审核） |
| `is_active` | boolean | |
| `created_by` / `updated_by` | uuid FK | |
| `created_at` / `updated_at` | timestamptz | |

索引：`(category, is_active)`、GIN(`tags`)、GIN(`metric_keys`)。

**`prompt_template`**（提示词模板，版本化）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `key` | varchar | 模板键，如 `report_interpretation` |
| `version` | integer | |
| `description` | varchar | |
| `system_prompt` | text | 系统提示词 |
| `output_schema` | jsonb | 期望输出 JSON Schema |
| `is_active` | boolean | |
| `created_by` / `updated_by` | uuid FK | |
| `created_at` / `updated_at` | timestamptz | |

约束：`UNIQUE (key, version)`；部分唯一索引 `UNIQUE (key) WHERE is_active`。

**`interpretation_report`**（解读报告）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `event_id` | uuid FK → disaster_event | |
| `snapshot_id` | uuid FK → analysis_snapshot | 报告依据的快照 |
| `warning_assessment_id` | uuid FK → warning_assessment nullable | 报告依据的预警评估 |
| `title` | varchar | |
| `status` | varchar | `queued` / `generating` / `ready` / `failed` |
| `sections` | jsonb | 报告章节结构（摘要、信号解读、行动窗口、建议、局限性、引用） |
| `model_name` | varchar nullable | 实际使用的模型 |
| `prompt_template_version` | varchar nullable | 模板键+版本 |
| `generated_by` | varchar | `llm` / `template`（降级） |
| `input_digest` | varchar | 输入包摘要，便于复现 |
| `error_message` | text nullable | |
| `created_by` | uuid FK nullable | |
| `created_at` / `completed_at` | timestamptz | |

索引：`(event_id, created_at desc)`、`(snapshot_id)`、`(status)`。

**`llm_invocation`**（LLM 调用审计）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `report_id` | uuid FK → interpretation_report nullable | |
| `provider` / `model_name` | varchar | |
| `prompt_template_version` | varchar | |
| `input_digest` | varchar | |
| `request_meta` / `response_meta` | jsonb | 请求参数摘要与响应元信息（不存完整敏感提示词时存摘要或受控副本） |
| `prompt_tokens` / `completion_tokens` | integer | |
| `latency_ms` | integer | |
| `status` | varchar | `succeeded` / `failed` / `rejected_by_validation` |
| `error_message` | text nullable | |
| `created_at` | timestamptz | |

索引：`(report_id)`、`(created_at desc)`。

**`audit_log`**（配置与敏感操作审计）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | uuid PK | |
| `actor_id` | uuid FK nullable | |
| `action` | varchar | 如 `warning_policy.activate` |
| `resource_type` / `resource_id` | varchar / varchar | |
| `detail` | jsonb | 差异摘要 |
| `created_at` | timestamptz | |

索引：`(resource_type, resource_id)`、`(created_at desc)`。

## 4. JSONB 载荷治理

- 所有 JSONB 契约载荷必须带版本标识：快照用 `contract_version` 列；预警评估/报告章节在载荷内记录 `schema_version`。
- JSONB 仅存结论性结构化数据与配置，不存原始逐时序列、栅格像素；原始数据留在数据卷。
- 读取方（`ai-service`、`backend`）必须做契约版本校验与 Pydantic/DRF 序列化校验，版本不兼容时明确报错。
- 常用检索字段（状态、事件、版本、时间）禁止只放在 JSONB 内，必须建关系列与索引；JSONB 内不建跨表外键。
- 为控制膨胀，快照 `payload` 只保留展示与解读所需字段；大型数组（概率序列、快照帧元数据）可拆到 `snapshot_artifact` 的表格/JSON 文件中，`payload` 存摘要与 URI。

## 5. Redis 缓存设计

Redis 只存可重建数据，不作为事实来源：

| 键模式 | 内容 | TTL / 失效 |
|---|---|---|
| `overview:{snapshot_id}` | 态势总览读模型 | 5–15 分钟；快照激活/策略切换时删除 |
| `rulers:{snapshot_id}:{threshold_digest}` | 标尺集合 | 10 分钟；阈值版本切换时新键自然生效 |
| `warning:{snapshot_id}:{policy_version}:{threshold_digest}` | 预警评估响应 | 10 分钟；同 `warning_assessment` 唯一键 |
| `job:{job_id}:status` | 任务状态热缓存（可选） | 短 TTL，写库为准 |
| `ratelimit:{actor}:{action}` | 限流计数 | 滑动窗口 TTL |

防雪崩/穿透：TTL 加随机抖动；未命中回源 `ai-service` 时加互斥锁（或单飞）避免并发击穿；不存在的快照短 TTL 缓存空结果。

## 6. 文件产物与数据生命周期

- 目录约定：`artifacts/{event_id}/{snapshot_version}/{kind}/...`，导出文件 `exports/{event_id}/{report_id}/...`；临时文件原子改名后登记数据库。
- 不可变性：`analysis_snapshot`（`succeeded` 后）、`warning_assessment`、`interpretation_report`（`ready` 后）、`snapshot_artifact` 不原地修改；修订通过新版本或新记录。
- 删除策略：默认只归档（`archived`），不物理删除；清理任务仅清理失败/草稿快照及其未被引用的产物，且需管理员确认；清理与备份策略由运维脚本负责。
- 备份：PostgreSQL 定期逻辑备份 + 数据卷快照；恢复演练至少覆盖“快照 + 报告 + 产物”一致性。

## 7. 种子数据

首版仅需最小种子数据即可演示完整链路：

1. 一条区域与一条事件记录（吉隆 2026-08-26 链式灾害，事件坐标与口岸坐标）;
2. 数据源与数据集的登记记录，映射参考数据集文件路径（原始/清洗产物挂载到数据卷）；
3. 默认的 `threshold_rule` 与 `warning_policy`（按竞赛参数整理为配置，可后续在界面编辑）；
4. 知识卡片：指标释义（人话名与口径）、阈值依据、三级行动预案、历史案例若干（含竞赛证据文档中的写作纪律与局限）；首版可由工程侧依据参考 pipeline 的证据文档整理演示内容，但**等级行动预案与责任提示必须标注 `review_status=draft`，由业务专家审核后改为 `reviewed`**，界面与报告均显示“示例内容，待专家审核”；
5. 默认 `prompt_template`（报告解读模板）。

种子通过管理命令或固定 fixture 写入，可重复执行且幂等。

## 8. 留给实现者的决策

- 精确列类型、长度、是否可空与 Django 模型字段映射；
- PostGIS 扩展启用方式与几何列索引细节；
- `auth_user` 采用 Django 内置用户还是自定义用户模型的最终取舍（不影响本设计实体关系）；
- `payload` 中大型序列拆分到什么文件格式（Parquet/CSV/JSON）及命名细节；
- 备份、清理脚本与归档策略的具体运维参数。
