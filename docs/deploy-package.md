# CascDAI 服务器部署

**只有一台新服务器时，按第一节到第三节操作。** 单机脚本会启动 PostgreSQL 16 / PostGIS、Redis 和 RabbitMQ，创建数据库角色、执行迁移，并启动 Nginx、Django、FastAPI、Celery 和定时任务。已有外部数据库、缓存和队列的环境见第四节。两种方式选一种即可。

## 一、制作和上传

在开发机仓库根目录运行 `python package_deploy.py`，Windows 也可以双击 `package_deploy.cmd`。需要 Python 3.11+、Node.js 22.12+ 和 npm。脚本从锁文件安装依赖，在临时目录执行生产构建，再生成根目录的 `deploy.zip`。失败时保留旧包，请核对本次输出的 SHA256。只上传新生成的压缩包。解压后可在 `DEPLOY.md` 查看本文。

## 二、准备服务器和解压

以下使用 **Ubuntu 24.04、Bash、常规 root 模式 Docker**。服务器需要能下载容器镜像、Debian 和 Python 软件包。Vue 前端已构建，无需在服务器上安装 Node.js。准备一个解析到服务器的域名及对应的 HTTPS 完整证书链和未加口令的私钥。为网站放通 TCP 80、443，确保端口空闲。数据库、缓存和队列均不发布宿主机端口。

首次安装请参考 [Docker 官方安装说明](https://docs.docker.com/engine/install/ubuntu/)。已安装 Docker Engine、Buildx 和 Compose 插件时，跳过添加仓库和安装 Docker 的几行。

```bash
sudo -i
apt-get update
apt-get install -y ca-certificates curl unzip openssl python3-cryptography

# 仅未安装 Docker 的 Ubuntu 主机需要以下步骤
install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
docker compose version
```

假设已将压缩包上传到 `/tmp/deploy.zip`，请在同一 root 会话中执行。每次解压到新目录，避免混入旧文件。

```bash
sha256sum /tmp/deploy.zip
release=$(mktemp -d /opt/cascdai.XXXXXXXX)
unzip -q /tmp/deploy.zip -d "$release"
cd "$release"
pwd
```

## 三、单台新服务器

### 为什么数据库地址是 postgres

单机编排中数据库服务名就是 `postgres`。后端容器通过 [Compose 内部网络](https://docs.docker.com/compose/how-tos/networking/)解析这个名字。初始化会自动写入 `POSTGRES_HOST=postgres`、`POSTGRES_PORT=5432`、`POSTGRES_DB=cascdai`。无需申请数据库域名，也不用填写服务器公网 IP。容器里的 `localhost` 指向容器自身。

### 首次安装

确认 Docker 数据卷目录和 `/srv/cascdai/artifacts` 所在的持久磁盘具备所需的加密和备份措施。用实际的网站域名替换 `casc.example.org`，下例使用已有的 Let's Encrypt 证书路径。如果证书在其他位置，把最后两个参数替换为实际文件路径。命令在解压目录执行。若命令失败，先处理错误再继续。

```bash
domain=casc.example.org
python3 deploy_single.py init "$domain" "/etc/letsencrypt/live/$domain/fullchain.pem" "/etc/letsencrypt/live/$domain/privkey.pem"
python3 deploy_single.py up
python3 deploy_single.py seed
curl -fsS "https://$domain/api/v1/healthz"
```

- `init` 只执行一次。它把配置写入 `/etc/cascdai/single/production.conf`，生成独立随机密码和内部 TLS 证书，把网站证书复制到同目录下的 `secrets`。密钥目录仅 root 可进入，容器按需只读挂载单个文件。网站证书必须与域名匹配、在有效期内，并由客户端信任。
- `up` 构建应用镜像，启动内部依赖，设置角色授权，执行迁移并等待服务就绪。首次下载和构建可能耗时数分钟。
- `seed` 初始化吉隆历史案例和管理员，按提示输入两次 16–128 位密码。健康接口应返回 `{"status":"ok"}`。在浏览器打开网站，使用 `admin` 和刚设置的密码登录。个人模型可在侧栏“个人设置”中填写。

### 检查、备份和升级

```bash
python3 deploy_single.py ps
python3 deploy_single.py logs
dc=(docker compose -p cascdai-single --env-file /etc/cascdai/single/production.conf -f deploy/compose/docker-compose.prod.yml -f deploy/compose/docker-compose.single.yml)
"${dc[@]}" exec postgres pg_isready -U postgres -d cascdai
```

升级前备份 PostgreSQL、`/srv/cascdai/artifacts` 和 `/etc/cascdai/single`，将密钥和数据库备份分开加密保管。切勿删除原密钥或执行 `down -v`。数据库和消息队列使用命名卷。重新解压新包后只运行 `python3 deploy_single.py up`。已初始化的库无需再次执行 `init` 或 `seed`。

网站证书续期后，将新证书链和私钥同步至 `/etc/cascdai/single/secrets/fullchain.pem` 和 `privkey.pem`，私钥保持 root 只读。执行上面定义的 `"${dc[@]}" up -d --no-deps --force-recreate nginx`。内部证书有效期三年，请提前安排轮换。单机部署不提供跨主机容灾。

## 四、已有外部服务时的独立部署方式

本节只适用于已有 TLS PostgreSQL 16/PostGIS、Redis 和 RabbitMQ 的环境。跳过第三节。在解压目录执行以下命令。升级时沿用现有配置。项目的 Celery 5.4 需要临时非独占队列。外部 RabbitMQ 若拒绝 `transient_nonexcl_queues`，请让管理员核对兼容性。单机脚本已为所用的 RabbitMQ 版本配置该选项。

```bash
install -d -m 0700 /etc/cascdai /etc/cascdai/secrets
install -d -o 10001 -g 10001 -m 0750 /srv/cascdai/artifacts
conf=/etc/cascdai/production.conf
if [ ! -f "$conf" ]; then install -m 0600 production.conf.example "$conf"; fi
vi "$conf"
```

填写实际域名、数据库和角色名。以下为示例值。云数据库的 `POSTGRES_HOST` 取实例连接信息中的内网主机名，须与数据库的 [TLS 证书](https://www.postgresql.org/docs/16/libpq-ssl.html)匹配。端口单独填写。所有容器都应能访问并验证相应服务，使用私有 CA 时要将其加入后端镜像的系统信任库。

```ini
PUBLIC_HOST=casc.example.org
SECRETS_DIR=/etc/cascdai/secrets
ARTIFACTS_DIR=/srv/cascdai/artifacts
POSTGRES_HOST=db.example.org
POSTGRES_PORT=5432
POSTGRES_DB=cascdai
POSTGRES_USER=casc_app
AI_POSTGRES_USER=casc_ai
MIGRATION_USER=casc_migrate
```

在 `SECRETS_DIR` 下通过密钥管理工具提供下表所列文件，每个文件一个值。应用凭据建议 `root:10001`、`0440`，网站私钥 `root:root`、`0400`。服务口令使用独立随机值，至少 12 位。

| 文件 | 内容 |
| --- | --- |
| `db_password`、`ai_db_password`、`migration_password` | 对应上面的业务、只读 AI 和迁移角色口令 |
| `redis_url` | 完整的 `rediss://` 连接串，含口令、主机、端口和库号 |
| `broker_url` | 完整的 `amqps://` 连接串，含非 guest 用户、口令、主机、端口和 vhost |
| `django_key`、`inference_token` | 分别用 `secrets.token_urlsafe(64)` 和 `secrets.token_urlsafe(40)` 生成 |
| `llm_credential_key` | 用 `cryptography.fernet.Fernet.generate_key()` 生成的独立密钥，需与数据库配套恢复 |
| `llm_key` | 平台模型的 API Key，未配置时提供空文件 |
| `fullchain.pem`、`privkey.pem` | 网站证书链和私钥 |

由数据库管理员创建数据库及上述登录角色，并在目标库执行以下 SQL。

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
GRANT USAGE ON SCHEMA public TO casc_app, casc_ai, casc_migrate;
GRANT CREATE ON SCHEMA public TO casc_migrate;
ALTER DEFAULT PRIVILEGES FOR ROLE casc_migrate IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO casc_app;
ALTER DEFAULT PRIVILEGES FOR ROLE casc_migrate IN SCHEMA public
  GRANT USAGE ON SEQUENCES TO casc_app;
```

```bash
dc=(docker compose --env-file /etc/cascdai/production.conf -f deploy/compose/docker-compose.prod.yml)
"${dc[@]}" config --quiet
"${dc[@]}" build backend nginx
"${dc[@]}" run --rm --no-deps backend python manage.py check --deploy
"${dc[@]}" run --rm --no-deps migrate
```

首次迁移后由数据库管理员执行 `GRANT SELECT ON analysis_snapshots, threshold_rules, warning_policies TO casc_ai;`，并核对已有表和序列权限。部署检查可能提示 HSTS 子域名与预加载警告，需由域名管理方决定适用范围。

```bash
"${dc[@]}" up -d --wait
"${dc[@]}" ps
# 仅首次需初始化管理员和案例时执行
"${dc[@]}" exec backend python manage.py seed_demo --admin-only
```
