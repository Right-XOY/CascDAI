import os
import time
from pathlib import Path
from secrets import token_urlsafe

from cryptography.fernet import Fernet

from .base import *  # noqa: F403
from .base import ARTIFACTS_ROOT, LLM_CREDENTIAL_KEY, POSTGRES, SECRET_KEY

DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"


def development_key(path, generate=lambda: token_urlsafe(48)):
    # Create once with exclusive ownership. Other API workers may start concurrently.
    path.parent.mkdir(exist_ok=True, parents=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        for _ in range(30):
            key = path.read_text(encoding="ascii")
            if len(key) >= 40:
                return key
            time.sleep(0.05)
        raise RuntimeError("本地开发密钥文件不完整")
    with os.fdopen(fd, "w", encoding="ascii") as output:
        key = generate()
        output.write(key)
    return key


if SECRET_KEY in ("", "dev-insecure-secret-key", "change-me"):
    SECRET_KEY = development_key(ARTIFACTS_ROOT / ".dev-key")

if token_path := os.getenv("DEV_AI_TOKEN_FILE"):
    AI_SERVICE_TOKEN = development_key(Path(token_path))

if not LLM_CREDENTIAL_KEY and (not POSTGRES or os.getenv("DEV_LLM_KEY_PATH")):
    LLM_CREDENTIAL_KEY = development_key(
        Path(os.getenv("DEV_LLM_KEY_PATH", ARTIFACTS_ROOT / ".dev-llm-key")),
        lambda: Fernet.generate_key().decode("ascii"),
    )
