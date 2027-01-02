#!/usr/bin/env bash
# Offline CascDAI report validation update for the existing single-server Compose deployment.
# Usage: sudo bash fix_llm_ubuntu.sh [apply|status|rollback]
set -Eeuo pipefail
umask 077
fail() { printf '%s\n' "$*" >&2; exit 1; }
project=cascdai-single
backend=$project-backend-1
worker=$project-worker-1
conf=/etc/cascdai/single/production.conf
action=${1:-apply}
if [[ $action == status ]]; then
  docker exec "$backend" python manage.py shell -c '
from apps.llm.models import LLMInvocation
from apps.report.models import InterpretationReport
for r in InterpretationReport.objects.order_by("-created_at")[:3]:
    print(r.created_at, r.pk, "generated_by=", r.generated_by, r.model_name)
    for log in LLMInvocation.objects.filter(report=r).order_by("created_at"):
        print("  ",log.provider,log.status,log.error_message)
'
  exit 0
fi
[[ $action == apply || $action == rollback ]] || fail "参数应为 apply、status 或 rollback"
[[ -f $conf ]] || fail "找不到单机部署配置 $conf"
configs=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.config_files"}}' "$backend")
first=${configs%%,*}
[[ $first == */deploy/compose/docker-compose.prod.yml ]] || fail "无法定位生产部署目录，请核对 Compose 项目"
cd -- "${first%/deploy/compose/docker-compose.prod.yml}"
printf '部署目录 %s\n' "$PWD"
app=backend/apps/llm
backup=.cascdai-llm-backup
[[ -f $app/contract.py && -f $app/services.py && -f deploy/compose/docker-compose.single.yml ]] || fail "部署源码不完整"
[[ ! -L $backup && ! -L $app/contract.py && ! -L $app/services.py ]] || fail "检测到符号链接，已停止"
dc=(docker compose -p "$project" --env-file "$conf" -f deploy/compose/docker-compose.prod.yml -f deploy/compose/docker-compose.single.yml)
"${dc[@]}" config --quiet
image=$(docker inspect -f '{{.Config.Image}}' "$backend")
previous=$(docker inspect -f '{{.Image}}' "$backend")
[[ $image == cascdai-backend:* && $(docker inspect -f '{{.Image}}' "$worker") == "$previous" ]] || fail "API 与报告进程的镜像版本不匹配"
[[ $(docker image inspect -f '{{.Id}}' "$image") == "$previous" ]] || fail "镜像标签与运行版本不一致，已停止"
old_contract=70a3dcf8f7183a6716a6ee1464c9d995c8d8c30afbfc8c948cfd7dd4fdc1a91c
old_services=df0a4f98fab9d67454d34553dd126fe7af18c54eb477e90886e9022864baca1c
new_contract=33f29b21d961cc6f693e2addac45d47743f09d678e5e14f99988306e4911f938
new_services=d9103e8b1eccff9f23995ec170875ee5ccd10439f3ab563744fd3e4bd4d9d536
matches() {
  [[ $(sha256sum "$1/contract.py" | cut -d ' ' -f1) == "$2" &&
     $(sha256sum "$1/services.py" | cut -d ' ' -f1) == "$3" ]]
}
restart_services() {
  "${dc[@]}" up -d --no-deps --no-build --pull never --force-recreate \
    --wait --wait-timeout 180 --timeout 180 backend worker
}
restore() {
  matches "$backup" "$old_contract" "$old_services" || fail "原始文件备份缺失或已改变"
  old_image=$(cat "$backup/image-id")
  [[ $old_image =~ ^sha256:[0-9a-f]{64}$ ]] || fail "原始镜像记录无效"
  docker image tag "$old_image" "$image"
  install -m 0644 "$backup/contract.py" "$backup/services.py" "$app/"
  restart_services
  echo "已恢复原文件和原镜像。"
}
if [[ $action == rollback ]]; then
  matches "$app" "$new_contract" "$new_services" || fail "源码已变化，未执行回滚"
  [[ $(cat "$backup/fixed-id") == "$previous" ]] || fail "当前运行镜像不是本次修复版本"
  restore
  exit 0
fi
if matches "$app" "$new_contract" "$new_services"; then
  echo "已经是修复后的版本，无需重复安装。"
  exit 0
fi
matches "$app" "$old_contract" "$old_services" || fail "服务器文件与本补丁基线不一致，未覆盖本地修改。"
command -v patch >/dev/null || fail "请先执行 sudo apt-get install -y patch"
for c in "$backend" "$worker"; do
  docker exec "$c" python -c '
from hashlib import sha256
from pathlib import Path
import sys
actual = [sha256(Path("apps/llm",name+".py").read_bytes()).hexdigest() for name in ("contract","services")]
if actual != sys.argv[1:]: raise SystemExit("容器及宿主机文件不一致，未执行更新")
' "$old_contract" "$old_services"
done
mkdir -p "$backup"
stage=$(mktemp -d "$backup/new.XXXXXXXX")
cp "$app/contract.py" "$app/services.py" "$stage/"
patch -d "$stage" -p0 --batch --fuzz=0 <<'CASCDIALOG_PATCH'
--- contract.py
+++ contract.py
@@ -41,6 +41,8 @@
                 "plain_name",
                 "plain_meaning",
                 "state",
+                "state_label",
+                "window",
                 "thresholds",
                 "trend",
             )
@@ -60,6 +62,7 @@
     return dict(
         metrics=metrics,
         level=p["level"],
+        level_label=p["label"],
         policy_version=assessment.policy_version,
         evaluation_time=payload["meta"]["evaluation_time"],
         data_until=payload["meta"]["data_until"],
@@ -114,6 +117,22 @@
 
 
 NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?")
+BOUNDARY = re.compile(
+    r"预测了?事件|命中|置信区间|发生概率|已预测|恰好到达|必然|[Ll]\s*\d|紧急|警戒|"
+    r"立即疏散|(?:升级|提升|降级|调整)(?:预警)?(?:至|为)|(?:发布|启动|解除)\s*预警"
+)
+DISCLAIMER = re.compile(
+    r"(?:而非|并非|不是|不等于|不等同于|不代表|不表示|不能视为)\s*(?:事件|灾害)?"
+    r"(?:发生概率|置信区间)(?=$|[，。；、,;！）)])"
+)
+STATE_CLAIM = re.compile(
+    r"(?:状态|等级|级别|评估(?:结论|结果)?)\s*(?:为|是|[:：])?\s*(?:[Ll]\d\s*[（(]?)?"
+    r"(正常|关注|警戒|紧急)(?!阈值|门槛)"
+)
+
+
+class OutputRejected(ValueError):
+    """Safe diagnostic built only from field names and fixed reasons."""
 
 
 def numbers(value):
@@ -131,22 +150,83 @@
                 yield f"{value:.{places}%}"
 
 
+def _without_literals(text, values):
+    """Match whole evidence tokens, never their numeric fragments."""
+    tokens = sorted({v for v in values if v}, key=lambda v: (-len(v), v))
+    if not tokens:
+        return text
+    pattern = "|".join(map(re.escape, tokens))
+    return re.sub(rf"(?<![\w.-])(?:{pattern})(?![\w.-])", " ", text, flags=re.ASCII)
+
+
+def _check_explanation(text, data, key, refs):
+    metrics = data["metrics"]
+    metric = metrics[key] if key else None
+    scope = [metric] if metric else metrics.values()
+    field = f"signals.{key}" if key else "summary"
+    expected_label = metric["state_label"] if metric else data["level_label"]
+    if any(label != expected_label for label in STATE_CLAIM.findall(text)):
+        raise OutputRejected(f"{field} 的状态与评估不符")
+    # Remove matched facts only from the working copy used for validation.
+    # A UUID, a timestamp or '30d' in an identifier must not license a new measurement.
+    tokens = [*refs, data["evaluation_time"], data["data_until"]]
+    if metric:
+        tokens.append(key)
+        label = re.escape(expected_label)
+        labels = [t["label"] for t in metric["thresholds"]]
+        for threshold in labels:
+            text = re.sub(re.escape(threshold) + r"(?=阈值|门槛)", " ", text)
+        text = re.sub(rf"(?:状态(?:为|是|[:：])?|处于)\s*{label}", " ", text)
+    else:
+        tokens.extend([*metrics, "pi24"])
+        level = re.escape(data["level"])
+        label = re.escape(expected_label)
+        text = re.sub(
+            rf"(?<![a-zA-Z0-9_]){level}(?![a-zA-Z0-9_])(?:\s*[（(]?{label}[）)]?)?",
+            " ",
+            text,
+        )
+        text = re.sub(rf"(?:评估(?:结论|结果)?|等级|级别)(?:为|是|[:：])\s*{label}", " ", text)
+        text = re.sub(rf"(?<![\d.+-]){len(metrics)}\s*(?:项|个)(?:标尺|指标|信号)", " ", text)
+
+    text = _without_literals(text, tokens)
+    if re.search(r"assessment:|card:|modules\.|\d{4}-\d{2}-\d{2}T", text):
+        raise OutputRejected(f"{field} 的引用或时间与证据不符")
+    periods = {entry["trend"]["period"] for entry in scope}
+    windows = {entry["window"] for entry in scope}
+
+    def check_period(match):
+        if match[1] + "h" not in periods:
+            raise OutputRejected(f"{field} 的趋势时长与证据不符")
+        return " "
+
+    def check_window(match):
+        if match[1] + "d" not in windows:
+            raise OutputRejected(f"{field} 的统计窗口与证据不符")
+        return " "
+
+    text = re.sub(r"(?<![\d.+-])(\d+)\s*(?:小时|h)(?=的?趋势)", check_period, text)
+    text = re.sub(r"近\s*(\d+)\s*(?:天|日|d)", check_window, text)
+    text = DISCLAIMER.sub(" ", text)
+    if BOUNDARY.search(text):
+        raise OutputRejected(f"{field} 的等级、状态或措辞违反解释边界")
+    allowed = set(numbers(metric or data))
+    if metric and metric["unit"] == "%":
+        allowed.update(f"{n}%" for n in numbers(metric["current_value"]) if not n.endswith("%"))
+    if not set(NUMBER.findall(text)) <= allowed:
+        raise OutputRejected(f"{field} 含无依据的数值")
+
+
 def validate_output(result, data, schema):
     jsonschema.validate(result, SCHEMA)
     jsonschema.validate(result, schema)
     if set(result["signals"]) != set(data["metrics"]):
-        raise ValueError("信号键不符")
+        raise OutputRejected("信号键不符")
     refs = set(result["references"])
     if not refs.issubset(data["references"]) or data["references"][0] not in refs:
-        raise ValueError("引用无效")
+        raise OutputRejected("引用无效")
     if any(result[k] != data[k] for k in ("actions", "warning", "limitations")):
-        raise ValueError("不可修改预警、预案或局限")
-    for key, text in [("", result["summary"]), *result["signals"].items()]:
-        if re.search(
-            r"预测了?事件|命中|置信区间|发生概率|已预测|恰好到达|必然|[Ll][0-3]|紧急|警戒|立即疏散",
-            text,
-        ):
-            raise ValueError("违反解释边界")
-        allowed = set(numbers(data["metrics"][key] if key else data))
-        if not set(NUMBER.findall(text)) <= allowed:
-            raise ValueError("数值无依据")
+        raise OutputRejected("不可修改预警、预案或局限")
+    _check_explanation(result["summary"], data, None, refs)
+    for key, text in result["signals"].items():
+        _check_explanation(text, data, key, refs)
--- services.py
+++ services.py
@@ -11,9 +11,13 @@
 from apps.knowledge.models import DRAFT, KnowledgeCard
 from apps.report import services as reports
 
-from .contract import SYSTEM, fallback, packet, validate_output
+from .contract import SYSTEM, OutputRejected, fallback, packet, validate_output
 from .models import LLMInvocation, PromptTemplate
 from .personal import report_connection
+
+EXPLANATION_GUIDE = """summary 和 signals 请简明解释历史证据，不重复编号、时间戳、等级、阈值或数值清单。
+signals 逐项解释现象及局限，保留原始键名。仅用“相对指标”描述软风险。不得建议新行动或改变预警。
+所有引用标识只写入 references。warning、actions、limitations 必须与 evidence 中的对应字段完全一致。"""
 
 
 def dependencies(assessment):
@@ -37,6 +41,10 @@
 
 
 def call_provider(template, data, connection):
+    instructions = [SYSTEM]
+    if template.system_prompt != SYSTEM:
+        instructions.append(template.system_prompt)
+    instructions.append(EXPLANATION_GUIDE)
     response = httpx.post(
         connection.base_url + "/chat/completions",
         timeout=settings.LLM_TIMEOUT,
@@ -49,9 +57,7 @@
             "messages": [
                 {
                     "role": "system",
-                    "content": template.system_prompt
-                    if template.system_prompt == SYSTEM
-                    else SYSTEM + "\n" + template.system_prompt,
+                    "content": "\n".join(instructions),
                 },
                 {
                     "role": "user",
@@ -96,8 +102,12 @@
                 candidate = json.loads(raw)
                 validate_output(candidate, data, template.output_schema)
                 sections = candidate
-            except (ValueError, TypeError, jsonschema.ValidationError, jsonschema.SchemaError):
-                status, error = "rejected_by_validation", "输出未通过结构、引用或事实校验"
+            except OutputRejected as exc:
+                status, error = "rejected_by_validation", str(exc)
+            except (jsonschema.ValidationError, jsonschema.SchemaError):
+                status, error = "rejected_by_validation", "输出与报告结构要求不符"
+            except (ValueError, TypeError):
+                status, error = "rejected_by_validation", "模型响应格式或内容无效"
             except (httpx.HTTPError, KeyError, IndexError, AttributeError):
                 status, error = "failed", "供应商调用失败"
 
@@ -125,6 +135,12 @@
     notices = [a.response["notice"]]
     if mode == "template":
         notices.append("自动降级生成（确定性模板）")
+        if logs:
+            notices.append(logs[-1].error_message)
+        elif job.params.get("llm_revision"):
+            notices.append("提交时的个人模型配置已变更或失效")
+        else:
+            notices.append("未配置可用的报告模型")
     if any(c.review_status == "draft" for c in cards):
         notices.append(DRAFT)
     sections.update(
CASCDIALOG_PATCH
matches "$stage" "$new_contract" "$new_services" || fail "补丁文件校验失败"
short=${previous:7:12}
base=cascdai-llm-rollback:$short
fixed=cascdai-llm-fixed:$short
docker image tag "$previous" "$base"
printf 'FROM %s\nCOPY --chmod=0644 contract.py services.py /srv/backend/apps/llm/\n' "$base" > "$stage/Dockerfile"
docker build --network=none --pull=false -t "$fixed" "$stage"
docker run --rm --network none "$fixed" python -c '
from pathlib import Path
for n in ("contract", "services"):
    p = Path("apps/llm",n+".py")
    compile(p.read_bytes(),str(p),"exec")
'
cp "$app/contract.py" "$app/services.py" "$backup/"
printf '%s\n' "$previous" > "$backup/image-id"
docker image inspect -f '{{.Id}}' "$fixed" > "$backup/fixed-id"
echo "原文件和镜像已备份，接下来仅重建 backend 与 worker 容器。"
trap 'rc=$?; trap - ERR; echo "更新失败，正在恢复原版本。" >&2; restore; exit "$rc"' ERR
install -m 0644 "$stage/contract.py" "$stage/services.py" "$app/"
docker image tag "$fixed" "$image"
restart_services
for c in "$backend" "$worker"; do
  docker exec "$c" python manage.py shell -c 'from apps.llm.contract import OutputRejected; from apps.llm.services import EXPLANATION_GUIDE; print("LLM validation update OK")'
done
trap - ERR
echo "更新成功，请在工作台重新生成一份报告。历史报告保持原样。"
