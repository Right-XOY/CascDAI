import json
from functools import lru_cache

from casc_ai.schema import Snapshot
from django.conf import settings
from jsonschema import Draft202012Validator


@lru_cache
def validator(path):
    return Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))


def validate_snapshot(payload):
    error = next(validator(settings.SNAPSHOT_CONTRACT_PATH).iter_errors(payload), None)
    if error:
        raise ValueError(f"{error.json_path}: {error.message[:180]}")
    Snapshot.model_validate(payload)
