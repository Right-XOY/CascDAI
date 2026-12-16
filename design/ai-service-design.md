# CascDAI 在线推理与预警规则服务设计（ai-service）

> 范围：`ai-service`（FastAPI）的职责边界、分析快照消费契约、阈值标尺与三级预警/行动窗口的确定性规则引擎、情景试算与内部接口。
> 关联文档：[backend-design.md](./backend-design.md)、[database-design.md](./database-design.md)、[fronted-design.md](./fronted-design.md)。
> 设计深度：架构级。

## 1. 定位与边界

`ai-service` 是系统唯一的在线算法推理与解释计算服务，定位为 **只读、确定性、无状态** 的内部服务：

**做：**
- 消费已发布的 `analysis_snapshot`，组装面向业务的读模型（态势总览、信号列表、仿真摘要）；
- 把快照中的“当前值 / 阈值 / 背景分位”翻译为**阈值标尺状态**（正常 / 接近临界 / 超过临界等）；
- 用可配置的预警策略把标尺状态、触发评估结论、预报条件区间与仿真可达性映射为**三级预警等级与行动窗口**；
- 提供轻量**情景试算**（参数微调后的影响预估），不负责重仿真；
- 输出同时包含“通俗层”和“专业依据层”，供前端默认展示通俗层、折叠展示依据。

**不做：**
- 不调用 LLM，不生成自然语言报告（属于 `backend/apps/llm`）；
- 不运行训练、GIS/遥感预处理、二维仿真等重计算（属于 `ml-platform`，经 `backend` 调度）；
- 不做用户鉴权与权限（由 `backend` 统一处理，内网调用）；
- 不修改业务事实数据（只读 PostgreSQL；仅可写自身运行日志）。

**边界原则：LLM 不参与任何数值判定，规则引擎不调用 LLM。** 两者在 `backend` 汇聚：规则引擎产出确定性的预警评估，LLM 只把已有结论翻译成人话。

## 2. 分析快照消费契约

### 2.1 快照的生产与消费

- **生产者**：`ml-platform` 离线算法，由 `backend` 的 `analysis` 队列任务调用；输出写入 `analysis_snapshot.payload`（JSONB）与 `snapshot_artifact`（栅格/图件文件）。
- **消费者**：`ai-service`（在线读模型与规则引擎）、`backend/apps/llm`（解读输入）。
- **契约版本**：`payload.contract_version`；`ai-service` 只接受其支持的版本，遇到未知版本明确报错，不做静默降级。
- **不可变性**：快照一旦 `succeeded` 即不可改；重算生成新版本。

### 2.2 快照顶层结构（概念级）

```
{
  "contract_version": "1.0",
  "event":        { "id", "name", "event_time", "location": {lon, lat}, "gully": {lon, lat} },
  "meta":         { "algorithm_version", "config_hash", "evaluation_time", "data_until", "generated_at" },
  "modules": {
    "signals":    { ... },   // 信号关联与异常排序（对应竞赛 Q1 能力）
    "trigger":    { ... },   // 易发性、地形/物源/连通条件、降雨与融水阈值、事件评估（对应 Q2）
    "forecast":   { ... },   // 条件时间分布、概率曲线、空间影响包络（对应 Q3）
    "simulation": { ... }    // 双轨仿真、阶段转换、敏感性、快照时间序列（对应 Q4）
  },
  "artifacts": [ { "kind", "name", "storage_uri", "metadata" } ],
  "limitations": [ "..." ]   // 方法学与数据局限，供前端与 LLM 引用
}
```

### 2.3 各模块必须提供的业务字段

字段命名由迁移实现时与 `ml-platform` 共同冻结；以下是**语义要求**，不限定具体键名：

| 模块 | 必须提供 | 用途 |
|---|---|---|
| `signals` | 每个信号：稳定 key、人话名称、类别、窗口、当前值、单位、背景基准、方向（偏高/偏低）、趋势（上升/平稳/下降）、排序/共识度、通俗含义、专业依据引用 | 信号看板、阈值标尺、LLM 逐信号解读 |
| `trigger` | 静态易发性摘要、各静态门槛当前状态、源区失稳指数及阈值、降雨/融水阈值及事件期当前值、各分支判定结果（是否满足）、软风险值及背景分位 | 触发条件标尺、预警规则输入 |
| `forecast` | 条件时间区间（起止）、概率/风险率序列、最早达到阈值时刻、预警阈值与提前量、空间影响距离包络、方法局限 | 行动窗口推导、预警时间轴、空间影响范围 |
| `simulation` | 双轨路径与最终运动距离、是否触及承灾体、各时刻最大流深/相占比、到达时间、敏感性情景表、快照文件清单、模型适用范围 | 链式推演页、情景试算、L3 可达性判据 |

**硬约束**：快照只提供结论性指标与阈值，不携带原始逐时序列；所有供 LLM 使用的字段都必须能从快照直接取到，不要求 LLM 反算。

## 3. 阈值标尺模型

一线人员需要看到“现在这个信号离临界值还有多远”。`ai-service` 将阈值规则与快照当前值合成为**标尺**对象，而非让前端自行拼算：

```
Ruler {
  metric_key, display_name, plain_name, unit, direction,
  current_value, observed_at, window,
  thresholds: [ { key, label, value, operator, meaning } ],
  bands:      [ { state, label, upper_bound } ],       // 来自阈值规则版本
  state,                                               // normal | watch | alert | critical
  distance:   { to_next_threshold_ratio, next_threshold_label }, // 距下一个临界值的相对位置
  trend:      { direction, change_rate, period },
  plain_meaning,      // 一句话人话解释，如“近 30 天累计降水明显高于常年”
  evidence:   { snapshot_path, policy_version, technical: {...} }
}
```

- 标尺的**分档边界、状态名、方向（越高越危险 / 越低越危险）全部来自 `threshold_rule` 配置**，代码中不写死数值。
- 状态命名统一四档：`normal 正常`、`watch 关注`（接近临界）、`alert 警戒`（达到/超过阈值）、`critical 紧急`（显著超过或与承灾条件叠加）。阈值规则只需配置各档边界与对应标签。
- 每个标尺同时返回 `plain_meaning`（通俗层）和 `evidence.technical`（专业依据：分位数、背景分布、阈值来源、规则版本）。
- 多窗口信号（如 1/3/7/15/30 d）由快照显式给出主窗口，标尺不自行选窗。

## 4. 三级预警与行动窗口（核心）

### 4.1 三级定义

| 等级 | 名称 | 面向一线的一句话 | 典型判定依据（规则可配置） | 行动基调 |
|---|---|---|---|---|
| L1 | 关注 | “有信号在往上走，先盯住” | 任一关键信号进入 `watch`；或软风险达到背景高分位；或预测窗口内达到关注条件的概率出现 | 加密监测、核实数据、准备预案 |
| L2 | 警戒 | “临界条件接近满足，该准备了” | 触发阈值被触发（合取分支部分/全部满足），或预测模型给出未来窗口内达到触发条件的时间区间 | 启动预案、通知责任人、限制风险区活动 |
| L3 | 紧急 | “可能已经发生或即将影响承灾体，立即行动” | L2 成立且仿真/空间包络确认影响范围覆盖承灾体，或事件期触发条件确认成立 | 立即疏散、封控、上报 |

等级是**单调递进**的：同一评估时刻取满足条件的最高等级；低等级窗口仍保留展示，用于说明“何时开始需要关注”。

### 4.2 行动窗口的推导

行动窗口不是把分位数上下界直接抛给用户，而是把**条件时间区间 + 阈值首次到达时刻 + 仿真到达时间**按策略规则映射为“什么时候做什么”：

```
Forecast(条件概率序列, 最早达到阈值时刻, 条件区间)
        +
Ruler/Trigger(标尺状态, 触发达成情况)
        +
Simulation(是否可达承灾体, 到达时间范围)
        ↓ warning_policy（版本化配置）
{
  level: L1 | L2 | L3,
  window: { start, end, basis },      // 面向用户的行动时段
  actions: [ { text, priority, owner_hint } ],
  plain_summary: "预计 … 时段风险最高，建议 …",
  technical_basis: {
    policy_version, rule_ids,
    inputs: { probability_at_threshold, earliest_crossing, conditional_interval, reach_confirmed, ... }
  }
}
```

推导规则（示例，具体绑定由策略版本配置）：

- **L1 窗口**：从“首个信号进入 `watch`”或“预测概率进入关注区间”的最早时刻，到快照有效期末；
- **L2 窗口**：优先取预报模块给出的“达到触发阈值/预警阈值的最早时刻及条件区间”，映射为准备时段；若事件期触发条件已满足，则窗口从当前时刻开始；
- **L3 窗口**：仅当 L2 成立且仿真/包络确认承灾体可达时激活，窗口取仿真到达时间范围（有明确到达时间时）或 L2 窗口与影响范围的交集；未确认可达时 L3 不激活，并在详情中说明“需情景确认”，而不是直接给红色；
- **窗口与置信度**：区间宽度、覆盖率、数据缺失率等只进入 `technical_basis` 与“依据强度”标签（如“依据充分/依据有限”），不把“95% 条件区间”原词作为主文案；
- **时间锚点**：所有窗口推导以快照 `meta.evaluation_time` 为“当前时刻”，不使用服务器当前时间；快照同时给出 `data_until`。首版是历史事件复盘（评估时刻固化在快照内），同一套规则可直接用于后续实时值班（只需持续生成新快照）。响应中同时返回 `evaluation_time` 供前端标注“评估时刻/回放”。

### 4.3 规则表达与版本化

- `warning_policy` 存一条策略版本的等级定义与窗口规则，表达为**受限条件 DSL**（可序列化 JSON），支持的条件类型包括：
  - `ruler_state_at_least`：`{type, metric_key, state}`
  - `trigger_branch_met`：`{type, branch_key}`
  - `soft_risk_at_least`：`{type, metric_key, threshold}`
  - `forecast_probability_within`：`{type, horizon_h, threshold}`
  - `simulation_reach_confirmed`：`{type, target}`
  - 逻辑组合：`{op: "all_of" | "any_of", conditions: [...]}`、`{op: "not", condition: {...}}`
- 不引入通用脚本执行引擎；新增条件类型必须通过代码评审并升级 `policy_schema_version`。
- 每条规则带稳定 `rule_id`，评估结果 `warning_assessment.windows` 记录命中的 `rule_id` 与输入值，保证可复盘。
- 阈值规则、策略版本、评估结果均落库；`ai-service` 只负责计算，版本管理与发布由 `backend` 管理员完成。

### 4.4 输出分层（通俗层 vs 专业层）

所有预警与标尺响应同时包含：

- `plain`：等级名、一句话态势、行动窗口文案、建议行动、置信度标签；
- `technical`：原始分位/阈值/区间、命中规则、版本号、数据截止时间、局限说明。

前端默认渲染 `plain`；“为什么这么判断”抽屉展开 `technical`。LLM 解读只接收两者中的结构化字段，且必须保持同样口径（见 [backend-design.md](./backend-design.md) §6）。

## 5. 内部 API 清单

由 `backend` 内网调用，统一前缀 `/internal/v1`，响应携带 `snapshot_id`、`snapshot_version`、`policy_version`、`data_until`：

| 方法与路径 | 作用 | 说明 |
|---|---|---|
| `GET /snapshots/{snapshot_id}/overview` | 态势总览聚合 | 当前最高预警、关键信号摘要、数据新鲜度、链式阶段摘要 |
| `GET /snapshots/{snapshot_id}/signals` | 信号列表与排序 | 按“正在上升 + 接近临界”排序，返回通俗含义 |
| `GET /snapshots/{snapshot_id}/rulers` | 阈值标尺集合 | 可按 `metric_key` 过滤；读取当前生效阈值规则版本 |
| `GET /snapshots/{snapshot_id}/warning` | 三级预警与行动窗口 | 读取当前策略版本，返回 `plain` + `technical`，结果可缓存为 `warning_assessment` |
| `GET /snapshots/{snapshot_id}/simulation` | 链式推演摘要 | 双轨结果、阶段转换、敏感性表、快照产物引用 |
| `POST /snapshots/{snapshot_id}/scenarios` | 轻量情景试算 | 入参为允许范围内的参数覆盖；返回预估影响与等级变化提示；不落库为快照 |
| `POST /warning-policies/{policy_id}/preview` | 策略预览 | 用指定快照试算“如果启用该策略/阈值版本会怎样”，供管理员发布前核对 |
| `GET /healthz` | 健康检查 | 依赖就绪状态 |

约定：

- 请求/响应使用 Pydantic v2 严格模型，`extra="forbid"`；响应带 `contract_version`。
- 错误统一 `{code, message, detail, trace_id}`；快照不存在、不可用、版本不支持分别返回可区分错误码。
- 读接口全部可缓存；`POST` 试算与预览为瞬时计算，不写业务表。

## 6. 情景试算机制

- 目的：让一线人员/专家看到“如果河道掺水更强 / 摩擦更低 / 降雨阈值略降，结果怎么变”，同时避免在线触发重型二维仿真。
- 首版只支持快照已声明可试算的参数（`simulation.scenario_params` 白名单及取值范围）：
  1. 校验参数在允许范围内；
  2. 基于快照内敏感性情景表做确定性插值/查表，计算受影响指标（如运动距离、是否触及承灾体、阶段占比、估计到达时间）；
  3. 同步调用规则引擎，给出试算后预警等级与行动窗口变化；
  4. 返回结果时强制携带 `is_scenario=true` 与“情景推演不等于预报”的提示字段；
- **空间呈现边界**：首版试算只返回标量变化与到达关系（是否触及承灾体、估计到达时间），不生成新的空间多边形/淹没面；前端仅在地图上标注到达距离标记或高亮受影响沟道段，不伪造面图层。若后续需要空间叠面，必须扩展快照敏感性契约与计算方法后再做；
- 超出白名单或需要重算物理场的请求，由 `backend` 转为 `analysis` 队列的新仿真任务，产出新快照；`ai-service` 不承担该计算。

## 7. 模块结构（建议）

```
ai-service/
├── pyproject.toml
├── app/
│   ├── main.py                 # FastAPI 入口、生命周期、路由挂载
│   ├── core/
│   │   ├── config.py           # 环境配置
│   │   ├── db.py               # 只读数据库会话
│   │   ├── cache.py            # Redis 访问与缓存策略
│   │   └── errors.py           # 统一错误模型与 trace_id
│   ├── schemas/                # Pydantic v2 契约模型（快照、标尺、预警、试算）
│   ├── api/
│   │   ├── deps.py             # 依赖注入（会话、缓存、trace_id）
│   │   └── routes/             # overview / signals / rulers / warning / simulation / scenarios / health
│   └── services/
│       ├── snapshot_reader.py  # 快照读取与契约校验
│       ├── ruler_engine.py     # 标尺合成
│       ├── warning_engine.py   # 条件 DSL 求值、等级与行动窗口推导
│       └── scenario_engine.py  # 白名单校验与敏感性插值
```

- **无状态**：不保存会话，不做后台定时任务；重启即恢复。
- **依赖方向**：`api → services → schemas/repositories`；`services` 不反向依赖路由。
- **算法与规则解耦**：快照字段语义由契约冻结，新算法只要产出相同契约即可接入，不改 `ai-service` 代码。

## 8. 非功能与可观测

- **性能**：读模型走 Redis 缓存，命中不查库；标尺与预警计算是纯内存规则求值，不涉及重型计算；单次试算只做查表插值。
- **一致性**：响应带版本三元组（快照版本、策略版本、阈值版本摘要）；缓存键包含版本，策略切换自动失效。
- **安全**：仅内网可达；不接收文件上传；入参白名单与范围校验；不返回服务器路径，只返回受控 URI 引用。
- **可观测**：结构化日志带 `trace_id`、`snapshot_id`、`policy_version`；关键规则命中记录规则 ID 与输入摘要，便于排查“为什么是这个等级”。
- **局限展示**：快照 `limitations` 与预警 `technical` 中的方法学限制必须原样透传到响应，不允许在服务层吞掉。

## 9. 设计取舍与留给实现者

**取舍：**
- 规则引擎放在 `ai-service` 而非 LLM：保证可复现、可测试、等级可审计；LLM 只负责把确定性结论说人话。
- 规则用受限 JSON DSL 而非脚本引擎：可版本化、可校验、无任意代码执行风险；新条件类型需显式开发。
- 重计算不放在 `ai-service`：保持在线服务轻量稳定，重任务由 `backend` 调度到 `ml-platform`。

**留给实现者：**
- 快照契约的具体 JSON Schema 与字段冻结（需与 `ml-platform` 共同确定）；
- 条件 DSL 的完整语法与求值器实现细节；
- 阈值规则的初始种子值（可参考竞赛配置，但必须落为可编辑配置而非硬编码）；
- 缓存 TTL、Redis 失效策略的具体参数；
- 试算白名单参数及插值方法的实现细节。
