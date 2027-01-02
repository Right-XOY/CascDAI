"""Configure and run the production Compose stack on one Linux host."""

import argparse
import os
import re
import secrets
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

ROOT = Path("/etc/cascdai/single")
DATA = Path("/srv/cascdai/artifacts")
TRUST = Path("/etc/ssl/certs/ca-certificates.crt")
PROJECT = "cascdai-single"
CONF = "production.conf"


def write(path, value, mode=0o444):
    # Individual read-only bind mounts inside a root-only (0700) host directory.
    with path.open("xb") as stream:
        stream.write(value if isinstance(value, bytes) else value.encode())
    path.chmod(mode)


def internal_tls(folder):
    now = datetime.now(timezone.utc)
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "CascDAI internal CA")])
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    for service in ("ca", "postgres", "redis", "rabbitmq"):
        ca = service == "ca"
        key = ca_key if ca else rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = issuer if ca else x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, service)])
        builder = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=10))
            .not_valid_after(now + timedelta(days=1095))
            .add_extension(
                x509.BasicConstraints(ca=ca, path_length=0 if ca else None), critical=True
            )
        )
        if not ca:
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.DNSName(service)]), critical=False
            )
            pem = key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            write(folder / f"{service}.key", pem)
        cert = builder.sign(ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)
        write(folder / f"{service}.crt", cert)
    write(folder / "ca_bundle", TRUST.read_bytes() + b"\n" + (folder / "ca.crt").read_bytes())


def website(host, cert, key):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", host):
        raise SystemExit("请填写网站域名，不含协议、端口和路径")
    chain, private = cert.read_bytes(), key.read_bytes()
    leaf = x509.load_pem_x509_certificate(chain)
    pk = serialization.load_pem_private_key(private, password=None)
    if leaf.public_key().public_numbers() != pk.public_key().public_numbers():
        raise SystemExit("网站证书与私钥不匹配")
    subprocess.run(["openssl", "x509", "-in", str(cert), "-checkend", "0", "-noout"], check=True)
    check = subprocess.check_output(
        ["openssl", "x509", "-in", str(cert), "-checkhost", host, "-noout"]
    )
    if b"does match certificate" not in check:
        raise SystemExit("网站域名与证书不匹配")
    return chain, private


def initialize(host, cert, key):
    chain, private = website(host, cert, key)
    if ROOT.exists():
        raise SystemExit(f"{ROOT} 已存在。升级请执行 up，请勿覆盖已有密钥。")
    ROOT.mkdir(mode=0o700, parents=True)
    folder = ROOT / "secrets"
    folder.mkdir(mode=0o700)
    DATA.mkdir(mode=0o750, parents=True, exist_ok=True)
    DATA.chmod(0o750)
    os.chown(DATA, 10001, 10001)
    internal_tls(folder)
    write(folder / "fullchain.pem", chain)
    write(folder / "privkey.pem", private, 0o400)
    for name in (
        "pg_admin",
        "db_password",
        "migration_password",
        "ai_db_password",
        "django_key",
        "inference_token",
    ):
        write(folder / name, secrets.token_urlsafe(48))
    write(folder / "llm_key", "")
    write(folder / "llm_credential_key", Fernet.generate_key())
    redis, broker = secrets.token_urlsafe(36), secrets.token_urlsafe(36)
    write(folder / "redis_url", "rediss://" + f":{redis}@redis:6379/0")
    write(folder / "broker_url", "amqps://" + f"casc:{broker}@rabbitmq:5671//")
    write(folder / "pg_hba", "local all all trust\nhostssl all all all scram-sha-256\n")
    write(
        folder / "redis.conf",
        f"""port 0
tls-port 6379
tls-cert-file /run/redis.crt
tls-key-file /run/redis.key
tls-ca-cert-file /run/ca.crt
tls-auth-clients no
requirepass {redis}
""",
    )
    write(
        folder / "rabbitmq.conf",
        f"""listeners.tcp = none
listeners.ssl.default = 5671
# Celery 5.4 uses transient non-exclusive control queues for worker discovery.
deprecated_features.permit.transient_nonexcl_queues = true
ssl_options.cacertfile = /run/ca.crt
ssl_options.certfile = /run/broker.crt
ssl_options.keyfile = /run/broker.key
ssl_options.verify = verify_none
ssl_options.fail_if_no_peer_cert = false
default_user = casc
default_pass = {broker}
""",
    )
    write(
        ROOT / CONF,
        f"""PUBLIC_HOST={host}
SECRETS_DIR={folder.as_posix()}
ARTIFACTS_DIR={DATA.as_posix()}
RELEASE_TAG=single
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=cascdai
POSTGRES_USER=casc_app
AI_POSTGRES_USER=casc_ai
MIGRATION_USER=casc_migrate
LLM_BASE_URL=
LLM_MODEL=
LLM_TIMEOUT=25
LLM_CONCURRENCY=2
""",
        0o600,
    )
    print(f"已生成 {ROOT / CONF}，数据库地址为 postgres:5432。请继续执行 up。")


def compose(*args, **options):
    if not (ROOT / CONF).is_file():
        raise SystemExit("请先执行 init 初始化单机配置")
    command = [
        "docker",
        "compose",
        "-p",
        PROJECT,
        "--env-file",
        str(ROOT / CONF),
        "-f",
        "deploy/compose/docker-compose.prod.yml",
        "-f",
        "deploy/compose/docker-compose.single.yml",
    ]
    # Don't let database variables from the operator's shell override this installation.
    names = {line.partition("=")[0] for line in (ROOT / CONF).read_text().splitlines()}
    env = {k: v for k, v in os.environ.items() if k not in names}
    subprocess.run(
        [*command, *args], cwd=Path(__file__).resolve().parent, env=env, check=True, **options
    )


def sql(script):
    compose(
        "exec",
        "-T",
        "postgres",
        "psql",
        "-X",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "postgres",
        "-d",
        "cascdai",
        input=script.encode(),
    )


def up():
    compose("config", "--quiet")
    compose("build", "backend", "nginx")
    compose("up", "-d", "--wait", "postgres", "redis", "rabbitmq")
    sql("""
CREATE EXTENSION IF NOT EXISTS postgis;
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT * FROM (VALUES ('casc_app','db_password'),('casc_migrate','migration_password'),
                                 ('casc_ai','ai_db_password')) AS roles(account, file_name)
  LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname=r.account) THEN
      EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L', r.account,
                     pg_read_file('/run/secrets/' || r.file_name));
    END IF;
  END LOOP;
END $$;
GRANT USAGE ON SCHEMA public TO casc_app, casc_migrate, casc_ai;
GRANT CREATE ON SCHEMA public TO casc_migrate;
ALTER DEFAULT PRIVILEGES FOR ROLE casc_migrate IN SCHEMA public
  GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO casc_app;
ALTER DEFAULT PRIVILEGES FOR ROLE casc_migrate IN SCHEMA public GRANT USAGE ON SEQUENCES TO casc_app;
""")
    compose("run", "--rm", "--no-deps", "migrate")
    sql("GRANT SELECT ON analysis_snapshots,threshold_rules,warning_policies TO casc_ai;")
    compose("up", "-d", "--wait", "--wait-timeout", "240")
    compose("ps")


def main():
    parser = argparse.ArgumentParser(description="CascDAI 单机生产部署")
    commands = parser.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init", help="仅首次执行，创建配置和内部密钥")
    init.add_argument("host")
    init.add_argument("cert", type=Path)
    init.add_argument("key", type=Path)
    for action in ("up", "seed", "ps", "logs"):
        commands.add_parser(action)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("请在 Linux 服务器上使用 sudo 执行")
    if args.action == "init":
        initialize(args.host, args.cert, args.key)
    elif args.action == "up":
        up()
    elif args.action == "seed":
        compose("exec", "backend", "python", "manage.py", "seed_demo", "--admin-only")
    elif args.action == "logs":
        compose("logs", "--tail", "80")
    else:
        compose("ps")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"部署未完成。{exc}") from None
