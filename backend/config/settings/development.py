import os
import time
from secrets import token_urlsafe

from .base import *  # noqa: F403
from .base import ARTIFACTS_ROOT

DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"


def development_key():
    # Create once with exclusive ownership. Other API workers may start concurrently.
    path = ARTIFACTS_ROOT / ".dev-key"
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
        key = token_urlsafe(48)
        output.write(key)
    return key


if os.getenv("DJANGO_SECRET_KEY", "") in ("", "dev-insecure-secret-key"):
    SECRET_KEY = development_key()
