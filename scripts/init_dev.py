"""Create local development credentials without replacing existing passwords."""

import os
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
GENERATED = (
    "POSTGRES_PASSWORD",
    "RABBITMQ_DEFAULT_PASS",
    "SEED_ADMIN_PASSWORD",
    "SEED_EXPERT_PASSWORD",
    "SEED_OFFICER_PASSWORD",
)


def initialize(root):
    path = root / ".env"
    exists = path.exists()
    text = (path if exists else root / ".env.example").read_text(encoding="utf-8")
    lines = text.splitlines()
    values = {}
    for line in lines:
        name, sep, value = line.partition("=")
        if sep and not name.startswith("#"):
            values[name.strip()] = value.strip()

    additions = {}
    for name in GENERATED:
        if not values.get(name):
            additions[name] = token_urlsafe(36)
    if not values.get("CELERY_BROKER_URL"):
        user = values["RABBITMQ_DEFAULT_USER"]
        password = values.get("RABBITMQ_DEFAULT_PASS") or additions["RABBITMQ_DEFAULT_PASS"]
        additions["CELERY_BROKER_URL"] = (
            f"amqp://{quote(user, safe='')}:{quote(password, safe='')}@rabbitmq:5672//"
        )
    if exists and not additions:
        return
    for index, line in enumerate(lines):
        name = line.partition("=")[0].strip()
        if name in additions:
            lines[index] = f"{name}={additions.pop(name)}"
    lines.extend(f"{key}={value}" for key, value in additions.items())
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if exists else os.O_EXCL)
    with os.fdopen(os.open(path, flags, 0o600), "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    initialize(ROOT)
