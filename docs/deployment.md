# 预发与生产部署

本方案面向单台 Linux 容器主机。开发使用根目录 Compose。生产使用 `docker-compose.prod.yml`，预发在生产编排上叠加 `docker-compose.staging.yml`。两个环境使用独立主机、域名、数据库、队列、缓存、密钥及加密存储。都占用主机的 80 和 443 端口。

## 部署前

1. 在受控主机准备支持 Compose V2 的 Docker、DNS、服务器证书和独立的加密文件系统。服务只发布 Nginx 的端口。不要发布 Django 或 AI 端口。Nginx 负责 TLS 终止，并覆盖请求中的转发协议和来源地址。后端仅信任这一跳。单主机后端到 AI 的 HTTP 通信使用专用内部网络，每次请求均需服务令牌。跨主机部署应改用验证证书的 HTTPS。
2. 准备外部 PostgreSQL 16 和 PostGIS、Redis、RabbitMQ。使用镜像系统信任的证书和与证书匹配的主机名。私有 CA 需要先将根证书加入镜像的系统信任库。启用各服务的数据盘、快照和备份加密。编排不能验证外部卷是否已加密。
3. PostgreSQL 由管理员预装 PostGIS。迁移角色在应用 schema 内拥有建表与建触发器权限。业务角色只授予业务表的读写与序列使用权，不授予 DDL 或超级用户权限。可为迁移角色设置默认授权。AI 角色只需对 `analysis_snapshots`、`threshold_rules`、`warning_policies` 执行 SELECT。限制 Redis、RabbitMQ 和 PostgreSQL 的网络来源。Redis 使用独立实例或库，RabbitMQ 使用独立 vhost。Celery 任务状态保存在 PostgreSQL。
4. 在仓库外创建 `ARTIFACTS_DIR`，检查其加密挂载已生效，并设置所有者 `10001:10001`、权限 `0750`。输入文件只供应用读取。Nginx 以只读挂载访问属组可读的产物。旧卷迁移前先备份，核实已有文件的所有者、权限和路径。
5. 复制根目录 `.env.production.example` 为 `.env.production`，填写域名、绝对路径、数据库名和三个独立角色名。`PUBLIC_HOST` 只填写一个小写完整主机名，不含协议、路径、端口或通配符。预发使用 `.env.staging.example` 和单独的 `.env.staging`。不要加载开发环境的 `.env`。

## 凭据与权限

由宿主机密钥管理流程提供 `SECRETS_DIR`。目录放在仓库外，建议属主 root、权限 `0700`。每个文件只存一个值，结尾可有换行。容器使用按服务挂载的文件。应用凭据建议 `root:10001`、`0440`，TLS 私钥 `root:root`、`0400`。请按实际 UID 映射验证读取权限。勿将密钥写入构建参数、镜像层、前端环境文件或命令行。

| 文件 | 内容与读取方 |
| --- | --- |
| `django_key` | API 专用签名密钥。可用 `secrets.token_urlsafe(64)` 生成，至少 50 字符 |
| `inference_token` | API 和 AI 共享的独立随机 ASCII 令牌，至少 32 字符 |
| `db_password` | 业务用户口令，供 API、任务和调度使用 |
| `migration_password` | 仅迁移任务使用 |
| `ai_db_password` | 仅 AI 只读用户使用 |
| `broker_url` | `amqps://用户:编码后的口令@主机:5671/vhost`，API、任务和调度使用 |
| `redis_url` | `rediss://用户:编码后的口令@主机:6379/0`，仅 API 使用 |
| `llm_credential_key` | 必需。API 和报告 worker 共用的独立 Fernet 加密密钥，通过 `LLM_CREDENTIAL_KEY_FILE` 读取 |
| `llm_key` | 平台默认 API Key，仅报告 worker 使用。未提供平台默认密钥时保留空文件 |
| `fullchain.pem`、`privkey.pem` | Nginx 的完整证书链及匹配的私钥 |

数据库、Redis 和消息代理的口令至少 12 位，使用独立的随机值。连接 URL 的用户名、密码和 vhost 应做百分号编码，不附加查询串。生产配置固定校验证书与主机名。更换凭据后重建相关容器以重新挂载文件。轮换 Django 签名密钥会使现有登录全部失效。

首次部署或从旧版升级时，在已安装后端依赖的受控主机上进入对应环境的密钥目录，生成一次个人 API Key 的加密密钥。以下命令以独占方式创建文件，避免覆盖现有密钥。

```bash
umask 077
python -c 'from cryptography.fernet import Fernet; open("llm_credential_key", "xb").write(Fernet.generate_key())'
chown root:10001 llm_credential_key
chmod 0440 llm_credential_key
```

将该密钥单独托管和备份，恢复数据库时配套恢复。直接替换或丢失密钥会使原有个人配置无法解密，用户需重新输入 API Key。备份脚本不包含加密密钥。

报告 worker 需能访问所启用的 HTTPS 服务。OpenAI 和 DeepSeek 使用固定主机 `api.openai.com`、`api.deepseek.com`。可用 `LLM_BASE_URL` 配置第三个兼容服务，包含必要的版本路径，省略 `/chat/completions`、凭据及查询参数。该地址的主机名和 `LLM_MODEL` 对登录用户可见。修改地址后，选择平台服务的个人密钥需要重新填写。即使 `llm_key` 留空，用户仍可配置个人密钥。请根据事件摘要及知识卡片的数据出境要求限制报告 worker 的网络出口。

## 发布与验证

以下 Bash 命令在仓库根目录执行。先在预发演练。两套环境不要共用数据源。

```bash
prod=(docker compose --env-file .env.production -f deploy/compose/docker-compose.prod.yml)
stage=(docker compose --env-file .env.staging -f deploy/compose/docker-compose.prod.yml -f deploy/compose/docker-compose.staging.yml)
dc=("${stage[@]}")  # 生产发布使用 dc=("${prod[@]}")
"${dc[@]}" config --quiet
"${dc[@]}" build backend nginx
"${dc[@]}" run --rm --no-deps backend python manage.py check --deploy
"${dc[@]}" run --rm --no-deps migrate
```

迁移前先备份已有数据库和产物。首次迁移后检查业务与 AI 角色的表权限。升级旧系统时需应用 SimpleJWT 黑名单迁移，原登录会话需重新登录。HSTS 默认仅覆盖当前域名，生产为一年，预发为一小时。部署检查的 W005 和 W021 分别涉及子域名和预加载，需由域名管理方确认后再同步修改 Django 和 Nginx。

```bash
"${dc[@]}" up -d --wait
"${dc[@]}" ps
"${dc[@]}" exec backend python manage.py seed_demo --admin-only
```

最后一条命令仅在需要初始化吉隆案例和管理员时运行，首次创建 admin 会交互读取密码。不会创建一线或专家演示账号，也不会重置已有密码。已有开发库请勿直接用于生产。检查 HTTPS 证书链、HTTP 跳转、`/api/v1/healthz` 返回整体状态、登录刷新与注销、受保护文件下载以及报告任务。确认日志未出现凭据。故障回滚使用上一个已验证的镜像标签，涉及不兼容迁移时先在隔离环境验证恢复。

## 备份与恢复

使用 Bash、age 与 sha256sum。生产另需与数据库版本兼容的 pg_dump 和已配置的 libpq 服务名。备份账号只授予导出所需权限，密码通过受控的 pgpass 文件提供。将 age 私钥与备份分开保管，仅在恢复环境提供。开始前暂停写入并等待任务完成，防止数据库和文件清单错位。

```bash
export BACKUP_RECIPIENT="$(cat /secure/backup-recipient.pub)"
PGSERVICE=casc_backup bash scripts/backup.sh --env-file .env.production -f deploy/compose/docker-compose.prod.yml
# 本机开发未设置 PGSERVICE 时可直接执行 bash scripts/backup.sh
```

脚本只将密文写入 `backups/`。只有脚本成功退出且存在 `SHA256SUMS` 的目录才可用于恢复。定期将密文和校验清单复制到受限的异地存储。恢复时在独立的空数据库和加密空目录中操作，先验校验和，再用 age 解密并验证。以下命令在备份目录执行。

```bash
set -euo pipefail
sha256sum -c SHA256SUMS
age -d -i "$AGE_IDENTITY" db.dump.age | pg_restore --exit-on-error --no-owner --no-acl --dbname="service=casc_restore sslmode=verify-full"
age -d -i "$AGE_IDENTITY" artifacts.tar.gz.age | tar -xzf - -C "$RESTORE_DIR"
```

恢复后重新配置角色授权和产物权限，轮换登录签名密钥，再核对快照版本、产物校验和与导出结果。Redis 与队列不包含权威任务记录，恢复时使用空实例并核查未完成任务。
