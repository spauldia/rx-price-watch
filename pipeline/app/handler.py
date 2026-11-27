"""AWS Lambda entry point."""

import logging
from datetime import UTC, datetime

from app.dependencies import build_orchestrator
from app.models import RunRequest

logging.getLogger().setLevel(logging.INFO)


def handler(event: dict[str, object] | None, context: object) -> dict[str, object]:
    """Run the pipeline once. The event can set "year" and "publish", for example {"year": 2024, "publish": false}."""
    request = RunRequest.model_validate(event or {})
    result = build_orchestrator().run(request, datetime.now(UTC))
    return result.model_dump(mode="json")
