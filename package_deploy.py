"""Build CascDAI's production upload from the project manifests (Python 3.11+)."""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("需要 Python 3.11 或更高版本")
import tomllib

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "deploy.zip"
COMPOSE = Path("deploy/compose/docker-compose.prod.yml")
BACKEND = Path("deploy/docker/backend/Dockerfile")
FRONTEND = Path("deploy/docker/frontend/Dockerfile")
NGINX = Path("deploy/infra/nginx/production.conf.template")
SKIP = re.compile(
    r"(^|[._-])(tests?|spec|fixtures?|mocks?|coverage|logs?|cache|node_modules|"
    r"local|dev|development|staging|debug|secrets?|credentials?|private|passwords?|"
    r"tokens?|keys?|env|pem|p12|pfx|sqlite3?|bak|backup|__pycache__)([._-]|$)",
    re.I,
)
SENSITIVE = re.compile(
    rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|(?:sk-|ghp_|github_pat_)[a-zA-Z0-9_-]{24,}"
    rb"|(?:https?|postgres(?:ql)?|rediss?|amqps?)://[^\s/\"']*:[^/\s\"'@]+@"
    rb"|(?:api_key|secret_key|password|access_token|auth_token)[\"']?\s*[:=]\s*[\"'][^\"'\r\n]{8,}[\"']",
    re.I,
)
WEB = {
    ".html",
    ".js",
    ".css",
    ".woff2",
    ".woff",
    ".ttf",
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".ico",
    ".avif",
    ".json",
    ".wasm",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source(relative):
    path = ROOT / relative
    require(
        path.is_file() and path.resolve() == path and path.is_relative_to(ROOT),
        f"缺少文件或路径不安全：{relative}",
    )
    return path.read_bytes()


def allowed(path):
    return not path.is_absolute() and all(
        not part.startswith(".") and not SKIP.search(part) and "\\" not in part and ":" not in part
        for part in path.parts
    )


def files(folder, extensions):
    """Only visit known runtime trees. Do not follow symlinks or Windows junctions."""
    require(folder.is_dir() and folder.resolve() == folder, f"目录缺失或指向其他位置：{folder}")
    for path in sorted(folder.iterdir()):
        if not allowed(Path(path.name)) or path.resolve() != path:
            continue
        if path.is_dir():
            yield from files(path, extensions)
        elif path.is_file() and (path.suffix.lower() in extensions or path.name == "OFL.txt"):
            yield path


def detect():
    compose = source(COMPOSE).decode()
    docker = source(BACKEND).decode()
    require(
        all(
            x in compose
            for x in (
                str(BACKEND.as_posix()),
                "target: production",
                "config.settings.production",
                NGINX.name,
                "celery",
            )
        ),
        "生产编排已改变，请核对构建入口",
    )
    # The runtime image declares exactly which top-level Python projects it copies.
    roots = re.findall(r"^COPY ([\w-]+) \1\s*$", docker, re.M)
    packages = {}
    dependencies = set()
    for name in roots:
        manifest = Path(name, "pyproject.toml")
        if not (ROOT / manifest).exists():
            continue
        project = tomllib.loads(source(manifest).decode())
        for dependency in project["project"].get("dependencies", []):
            dependencies.add(re.split(r"[^a-zA-Z0-9_-]", dependency)[0].lower())
        modules = project["tool"]["setuptools"]["packages"]["find"]["include"]
        packages[name] = [Path(name, mod.removesuffix("*")) for mod in modules]
    require(
        {"django", "celery", "fastapi", "uvicorn", "numpy", "rasterio"} <= dependencies
        and "contracts" in roots
        and "data-platform" in packages,
        "后端运行清单不完整",
    )
    candidates = [
        p.parent
        for p in ROOT.glob("*/package.json")
        if f"context: ../../{p.parent.name}\n" in compose.replace("\r\n", "\n")
    ]
    require(len(candidates) == 1, "未找到唯一的生产前端构建目录")
    ui = candidates[0]
    package = json.loads(source(ui.relative_to(ROOT) / "package.json"))
    require(
        "vue" in package["dependencies"]
        and "vite" in package["devDependencies"]
        and "vite build" in package["scripts"]["build"]
        and (ui / "package-lock.json").is_file(),
        "前端构建方式已改变",
    )
    print(
        f"Vue + Vite (npm) · Django + Celery · FastAPI · Docker Compose + Nginx\n"
        f"运行目录：{ui.name}, {', '.join(roots)}",
        flush=True,
    )
    return ui, packages


def build(ui, work):
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    require(npm, "未找到 npm，请先安装 Node.js 22.12+")
    work.mkdir()
    # A clean build cannot inherit old dist files, .env.local or local npm scripts.
    for name in (
        "package.json",
        "package-lock.json",
        "vite.config.ts",
        "index.html",
        "env.d.ts",
        "tsconfig.json",
        "tsconfig.app.json",
        "tsconfig.node.json",
    ):
        (work / name).write_bytes(source(ui.relative_to(ROOT) / name))
    for sub in ("src", "public"):
        for path in files(ui / sub, WEB | {".vue", ".ts", ".scss"}):
            target = work / path.relative_to(ui)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("VITE_")}
    public = dict(
        re.findall(
            r"^(VITE_APP_TITLE|VITE_API_TIMEOUT_MS)=(.+)$",
            source(ui.relative_to(ROOT) / ".env.production").decode().replace("\r", ""),
            re.M,
        )
    )
    require(
        public.get("VITE_API_TIMEOUT_MS", "").isdigit() and public.get("VITE_APP_TITLE"),
        "缺少前端公开标题或请求超时配置",
    )
    env.update(public, NODE_ENV="production")
    subprocess.run(
        [npm, "ci", "--include=dev", "--prefer-offline", "--no-audit", "--no-fund"],
        cwd=work,
        env=env,
        check=True,
    )
    subprocess.run([npm, "run", "build"], cwd=work, env=env, check=True)
    require(
        (work / "dist/index.html").is_file() and any((work / "dist/assets").glob("*.js")),
        "前端构建未生成入口或脚本",
    )


def runtime(packages):
    for name, modules in packages.items():
        manifest = Path(name, "pyproject.toml")
        yield manifest, source(manifest)
        for module in modules:
            for path in files(ROOT / module, {".py"}):
                rel = path.relative_to(ROOT)
                if rel.as_posix() != "backend/config/asgi.py":
                    yield rel, source(rel)
    for rel in (
        Path("backend/manage.py"),
        Path("contracts/snapshot.schema.json"),
        COMPOSE,
        NGINX,
        Path("deploy/compose/docker-compose.single.yml"),
        Path("deploy_single.py"),
    ):
        yield rel, source(rel)
    yield Path("DEPLOY.md"), source("docs/deploy-package.md")

    # Use the same data allowlist as the ingest job, without executing application code.
    tree = ast.parse(source("data-platform/casc_data/registry.py"))
    registry = {
        s.targets[0].id: ast.literal_eval(s.value)
        for s in tree.body
        if isinstance(s, ast.Assign)
        and isinstance(s.targets[0], ast.Name)
        and s.targets[0].id in ("CASE", "FILES")
    }
    require(registry["FILES"], "数据注册表为空")
    for filename in registry["FILES"]:
        rel = Path("data-platform", registry["CASE"], filename)
        require(
            allowed(rel) and len(rel.parts) == 3 and rel.suffix in (".npz", ".csv"),
            "数据注册表中有非预期路径",
        )
        data = source(rel)
        require(
            data and not data.startswith(b"version https://git-lfs"), f"请先获取完整数据：{rel}"
        )
        yield rel, data

    # Retain the production stages. The server uses locally compiled dist without Node.
    backend = source(BACKEND).decode().replace("\r\n", "\n")
    before, dev, remaining = backend.partition("FROM runtime AS development")
    _, prod, after = remaining.partition("FROM runtime AS production")
    require(dev and prod, "后端 Dockerfile 阶段已改变")
    yield BACKEND, (before + prod + after).encode()
    front = source(FRONTEND).decode().replace("\r\n", "\n")
    _, stage, tail = front.partition("FROM nginx:")
    require(stage and "COPY --from=build /web/dist " in tail, "前端 Dockerfile 阶段已改变")
    yield FRONTEND, (stage + tail.replace("COPY --from=build /web/dist ", "COPY dist ")).encode()

    # Read only option names. Never copy values from a workstation or a populated example.
    defaults = {
        "POSTGRES_PORT": "5432",
        "RELEASE_TAG": "production",
        "LLM_TIMEOUT": "25",
        "LLM_CONCURRENCY": "2",
    }
    keys = re.findall(r"^([A-Z][A-Z_0-9]*)=", source(".env.production.example").decode(), re.M)
    require(
        {"PUBLIC_HOST", "SECRETS_DIR", "ARTIFACTS_DIR", "POSTGRES_HOST"} <= set(keys),
        "缺少生产配置模板字段",
    )
    yield (
        Path("production.conf.example"),
        "".join(f"{k}={defaults.get(k, '')}\n" for k in keys).encode(),
    )


def package():
    ui, packages = detect()
    with tempfile.TemporaryDirectory(prefix=".deploy-", dir=ROOT) as tmp:
        work = Path(tmp) / ui.name
        build(ui, work)
        payload = dict(runtime(packages))
        for path in files(work / "dist", WEB):
            payload[path.relative_to(tmp)] = path.read_bytes()
        for name in ("package.json", "package-lock.json"):
            payload[Path(ui.name, name)] = (work / name).read_bytes()
        for rel, data in payload.items():
            require(allowed(rel), f"包含不应上传的文件：{rel}")
            require(not SENSITIVE.search(data), f"疑似凭据，已中止打包：{rel}")
        # Limit the build contexts too, in case server-side configuration is added later.
        roots = [*packages, "contracts"]
        payload[Path(".dockerignore")] = (
            "**\n" + "".join(f"!{x}/\n!{x}/**\n" for x in roots)
        ).encode()
        payload[Path(ui.name, ".dockerignore")] = b"**\n!dist/\n!dist/**\n"
        required = [
            "backend/config/settings/production.py",
            "backend/config/wsgi.py",
            "backend/apps/disaster/management/commands/seed_demo.py",
            "ai-service/casc_ai/main.py",
            "ml-platform/casc_ml/pipeline.py",
            f"{ui.name}/dist/index.html",
        ]
        require(all(Path(p) in payload for p in required), "缺少运行入口")
        migrations = {p.relative_to(ROOT) for p in ROOT.glob("backend/apps/*/migrations/[0-9]*.py")}
        require(migrations and migrations <= payload.keys(), "未完整收录数据库迁移")
        archive = Path(tmp) / OUTPUT.name
        with zipfile.ZipFile(archive, "w") as bundle:
            for rel, data in sorted(payload.items()):
                info = zipfile.ZipInfo(rel.as_posix(), time.localtime()[:6])
                info.create_system = 3
                info.external_attr = 0o100644 << 16  # The runtime container runs as UID 10001.
                bundle.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(archive) as bundle:
            require(
                bundle.testzip() is None and len(bundle.namelist()) == len(payload), "ZIP 校验失败"
            )
        archive.replace(OUTPUT)
        print(
            f"打包成功：{OUTPUT}\n{len(payload)} 个文件，含 {len(migrations)} 个迁移，"
            f"{OUTPUT.stat().st_size / 1024**2:.2f} MiB"
        )
        with OUTPUT.open("rb") as stream:
            print("SHA256", hashlib.file_digest(stream, "sha256").hexdigest())


if __name__ == "__main__":
    try:
        package()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"打包失败，未发布新压缩包。{exc}")
