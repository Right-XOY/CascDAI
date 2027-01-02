from .production import *  # noqa: F403

# Limit the HSTS lifetime while rehearsing a new hostname and certificate.
SECURE_HSTS_SECONDS = 3600
