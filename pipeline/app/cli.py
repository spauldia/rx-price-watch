"""Runs the pipeline on your computer."""

import argparse
import logging
from datetime import UTC, datetime

from app.dependencies import build_orchestrator
from app.models import RunRequest


def main() -> None:
    """Parse the command line and run the pipeline once."""
    parser = argparse.ArgumentParser(description="Run the Rx Price Watch pipeline once.")
    parser.add_argument("--year", type=int, help="NADAC year to load (default: the newest)")
    parser.add_argument("--no-publish", action="store_true", help="load data without writing the page files")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    result = build_orchestrator().run(RunRequest(year=args.year, publish=not args.no_publish), datetime.now(UTC))
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
