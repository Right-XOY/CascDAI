# CascDAI 接口说明

业务 API 统一使用 `/api/v1`，请求与响应采用 JSON。地图产物的下载前缀为 `/media/`。除登录、刷新和健康检查外，均需传入 `Authorization: Bearer <access>`。用户可传 `X-Trace-Id` 关联请求、任务日志和推理调用。

列表采用 `?page=1&page_size=20`，每页最多 100 条。响应字段为 `count`、`next`、`previous` 和 `results`。错误结构如下。

```json
{
  "code": "version_conflict",
  "message": "请提交正确的 expected_version 或 If-Match",
  "detail": {"detail": "请提交正确的 expected_version 或 If-Match"},
  "trace_id": "demo-request-01"
}
```

身份无效返回 401，权限不足返回 403，对象不存在或不属于当前事件返回 404，版本或状态冲突返回 409，入参格式和业务约束错误返回 400 或 422。推理服务不可用且没有可复用结果时返回 503。

## 账号和数据

| 请求 | 说明 |
| --- | --- |
| `POST /auth/login` | 传 `username`、`password`，返回 `access`、`refresh` |
| `POST /auth/refresh` | 传 `refresh`，返回新的 `access` |
| `GET /users/me` | 当前账号、显示名、所属单位、角色和版本 |
| `GET /users`、`POST /users`、`PATCH /users/{id}` | 管理员使用。可设置 `role`、`org`、`display_name`、`password`、`is_active` |
| `GET /regions`、`GET /events`、`GET /data-sources` | 列表及以 ID 为后缀的详情。管理员可 POST 创建或 PATCH 修改 |
| `DELETE /events/{id}` | 管理员归档事件，保留既有记录 |
| `GET /datasets` | 支持 `event_id`、`source_id`、`status`、`category`。返回时间、坐标系、校验和与质量摘要 |
| `GET /healthz` | 查看依赖就绪状态 |

角色为一线人员 `field_officer`、专家 `expert` 和管理员 `admin`。所有角色可读事件和报告、快速试算、生成和导出报告。专家和管理员还可以触发接入、分析和重仿真，切换快照及维护知识卡片。配置写入和用户管理只对管理员开放。

事件创建需要 `name`、`region`（区域 UUID）、带时区的 `event_time`、`location`（含 `lon`、`lat`）。`gully_location` 表示承灾体。新事件没有快照时，读模型返回 `{"state":"empty","snapshot_id":null}` 和提示。已有快照的事件禁止修改灾种、时刻和点位。更新用户、事件、区域和数据源时传当前资源的 `expected_version` 或 `If-Match`。

## 快照与读模型

`GET /events/{id}/snapshots` 返回版本摘要，`GET /snapshots/{id}` 获取完整快照，`GET /snapshots/{id}/artifacts` 获取产物清单。使用 `POST /snapshots/{id}/activate` 激活正式版本，传入原先激活版本的 `expected_version`，没有激活版本时传 0。情景快照只供独立查看。

以下路径接在 `/events/{id}` 后，均使用 GET。默认读取正在展示的成功快照。可加 `?snapshot_id=<uuid>` 回看指定版本。响应均含 `snapshot_id`、`snapshot_version`、`policy_version`、`threshold_digest`、`evaluation_time`、`data_until`、`limitations`、`notice`、`is_scenario`。前端以 `evaluation_time` 定位时间轴，`historical` 表示正在查看非激活版本。

| 路径 | 展示字段 | 可追溯依据 |
| --- | --- | --- |
| `/overview` | `plain.level`、`plain.plain_summary`、`plain.signals`、`plain.phases`、`plain.artifacts` | `technical.rules`、`technical.reach_confirmed` |
| `/signals` | `plain.items` 的名称、趋势、标尺与含义 | `technical.signals.items` 中的关联排名、多窗口、背景、历史，另有 `technical.trigger` |
| `/rulers` | `plain.items`，可按 `metric_key` 过滤 | `technical.rulers` 中的阈值来源、版本、快照路径与历史 |
| `/warning` | `plain.level`、`plain.windows` 和依据强度 `plain.strength` | `technical.rules`、`technical.forecast.series`、触发条件和标尺，顶层返回 `assessment_id` |
| `/warning/windows` | 各级窗口的 `active`、`start`、`end`、`basis`、`actions` 和 `notice` | 与预警共用同一评估 |
| `/simulation` | `plain.tracks` 双轨、`plain.scenario_params` 和地图产物 | `technical.simulation.sensitivity`、质量残差与适用范围 |

用 `GET /warning-assessments?snapshot_id=<uuid>` 找到历史评估，再访问 `GET /warning-assessments/{id}`。其中 `response` 保存当时的规则、输入和输出，不依赖正在生效的策略。

拼接 `/media/{storage_uri}` 获取已登记的快照文件，须带同一 JWT。例如前端可请求 Blob 后创建本地对象 URL。PNG 的 `bounds` 顺序为西、南、东、北，`metadata.time_s` 表示仿真开始后的秒数。路径投影采用 D8 沿程，快算不生成新面图层。

## 异步任务

| 请求 | 示例请求体 | 成功结果 |
| --- | --- | --- |
| `POST /events/{id}/ingest-jobs` | `{}` 或指定 `source_id` | `dataset_ids` |
| `POST /events/{id}/analysis-jobs` | `{}` 使用各类别最新文件，或传完整的 `dataset_ids` 数组 | `snapshot_id`、`version` |
| `POST /events/{id}/scenarios` | `{"mode":"heavy","params":{"mu":0.13,"E_w":0.0002}}` | 新情景快照 ID 和版本，不改变展示版本 |
| `POST /events/{id}/reports` | `{}` 或指定 `snapshot_id` | `report_id`、`generated_by` |
| `POST /reports/{id}/export` | `{"format":"pdf"}`，还可传 `md`、`markdown`、`html` | `download_url`、大小、校验和 |

以上请求返回 HTTP 202 和 `job_id`、`status_url`。使用返回的完整相对路径轮询，或调用 `GET /jobs/{id}`。状态依次为 `queued`、`running`、`succeeded`，其他终态为 `failed` 或 `cancelled`。成功后从 `result` 读取产物，失败时读取 `error_message`。导出文件从 `result.download_url` 鉴权下载。报告记录从 `GET /events/{id}/reports` 和 `GET /reports/{id}` 读取。任务执行期间以任务状态为准，报告正文仅在完成后入库。

- 客户端可传 `Idempotency-Key`。同一用户对相同目标、任务类型使用同一键会复用任务，入参不一致会返回 409。未传时按入参生成键。需要再次采集、生成或导出时，使用新键。
- 分析任务在数据集、算法版本和配置未变化时复用成功快照。强制重算需传 `{"force":true}` 及新键。强制分析仍复用论文的双轨基准，物理场重算用 `mode=heavy`。
- `GET /jobs?event_id=<uuid>` 可按事件过滤。专家和管理员可读取 `GET /jobs/{id}/log`、调用 `POST /jobs/{id}/cancel` 取消排队任务。管理员使用新键调用 `POST /jobs/{id}/replay` 重放失败或取消的任务。

## 快速情景与配置

`POST /events/{id}/scenarios` 默认使用快速模式。可选传 `snapshot_id`，请求体示例如下。

```json
{"mode":"quick","params":{"mu":0.08,"E_w":0.0007246}}
```

按所指定参数的归一化距离从 50 组 120 m 敏感性样本中取最近邻。返回 `plain.estimate`、`plain.previous_level`、`plain.level` 和新窗口，同时提供实际采用的样本参数。结果仅代表该组联合情景，不能据此推断单参数因果关系。参数越界会明确拒绝，避免一次快速请求意外启动高开销计算。需要重算时由专家显式提交 `heavy`。

| 参数 | 快速试算范围 | 60 m 重仿真范围 |
| --- | --- | --- |
| `mu` 高固相摩擦参数 | 0.05–0.20 | 0.03–0.30 |
| `xi` 湍流系数 | 100–500 | 80–700 |
| `E_s` 床料卷入率 | 0.0001–0.001 | 0–0.002 |
| `E_w` 河道掺水率 | 0.00001–0.001 | 0–0.0015 |

`/threshold-rules`、`/warning-policies`、`/prompt-templates`、`/knowledge-cards` 使用 GET 查询，支持 `?is_active=true`。POST 创建，PATCH 最新记录并传入其 `expected_version` 产生新版本。知识卡片修订后自动启用。其他配置通过 `POST /{资源}/{新记录ID}/activate` 发布，传入当前激活的版本号（无激活版本时传 0）。

`POST /warning-policies/{id}/preview` 接收 `snapshot_id` 和可选的 `threshold_ids`。同指标替换为指定版本，其余保留生效版本。预览不写评估、快照或正式缓存。配置修改可在 `/audit-logs` 查阅，供应商审计在 `/llm-invocations`，均限管理员。

默认策略取满足条件的最高等级。L1 依据关键标尺和软风险分位，L2 依据硬触发或未来 24 小时条件首达概率达到 0.20。L3 同时要求 L2 成立及仿真可达。默认四档标尺中，气象变量按异常方向取夏季背景分位，API、PDD 和失稳指数以标定值的 90%、100%、110% 为演示边界，软风险采用背景 P90、P95、P99。修改分档不改变原始快照的物理标定值。知识卡片和行动条目的 `draft` 提示须随内容展示。
