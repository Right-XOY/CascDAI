#!/usr/bin/env python
import os
import sys

from django.core.management import execute_from_command_line

if __name__ == "__main__":
    deployed = os.getenv("POSTGRES_HOST") or os.getenv("CASC_PROCESS")
    os.environ.setdefault(
        "DJANGO_SETTINGS_MODULE",
        "config.settings.production" if deployed else "config.settings.development",
    )
    execute_from_command_line(sys.argv)
