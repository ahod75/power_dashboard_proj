import argparse
import logging
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

DEFAULT_TZ = ZoneInfo("Europe/London")  # Default timezone for date handling

logger = logging.getLogger(__name__)


class Source(StrEnum):
    ELEXON = "elexon"
    OPEN_METEO = "open-meteo"


@dataclass(frozen=True)
class IngestionConfig:
    source: Source
    start_date: date
    end_date: date
    # NOTE: Extend this dataclass with additional configuration parameters as needed for different data sources.


def pull_elexon(config: IngestionConfig) -> None:
    raise NotImplementedError("Elexon data ingestion not implemented yet.")


def pull_open_meteo(config: IngestionConfig) -> None:
    raise NotImplementedError("Open Meteo data ingestion not implemented yet.")


# Mapping of data sources to their respective ingestion functions
SOURCES: dict[Source, Callable[[IngestionConfig], None]] = {
    Source.ELEXON: pull_elexon,
    Source.OPEN_METEO: pull_open_meteo,
}


def valid_date(value: str) -> date:
    try:
        return (
            date.fromisoformat(value)
        )  # expects YYYY-MM-DD
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"invalid date '{value}' (expected YYYY-MM-DD)"
        )


def get_default_dates() -> tuple[date, date]:
    today = datetime.now(
        DEFAULT_TZ
    ).date()  # Get today's date in Europe/London timezone
    start_date = today - timedelta(days=2)  # Default start date is 2 days ago
    end_date = today  # Default end date is today
    return start_date, end_date


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Runs data ingestion.")

    ## Add arguments for data source and date range
    parser.add_argument(
        "source",
        type=Source,
        choices=list(Source),
        help="Choose the data source to ingest.",
    )

    parser.add_argument(
        "--start-date",
        type=valid_date,
        help="Start date for data ingestion in YYYY-MM-DD format, overrides default. Inputs taken assumed to be in Europe/London timezone.",
    )
    parser.add_argument(
        "--end-date",
        type=valid_date,
        help="End date for data ingestion in YYYY-MM-DD format, overrides default. Inputs assumed to be in Europe/London timezone.",
    )

    return parser.parse_args(argv)


def run_ingestion(config: IngestionConfig) -> None:
    """
    Receives IngestionConfig dataclass object and runs the ingestion process for the specified source.
    """

    handler = SOURCES[
        config.source
    ]  # Retrieve the appropriate ingestion function based on the source.

    logger.info("Ingesting %s data...", config.source)

    handler(config)

    logger.info("Executed successfully.")
    # Nothing returned for successful execution


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
        stream=sys.stderr,
    )

    # Set default values for start_date, end_date
    start_date, end_date = get_default_dates()

    ## Step 1: get inputs for data source and date range

    ## CLI overrides default values if provided
    args = parse_args(argv)
    if args.start_date:
        start_date = args.start_date
    if args.end_date:
        end_date = args.end_date

    if start_date > end_date:
        logger.error("Start date cannot be after end date.")
        return 1  # Return 1 for exceptions

    ## Step 2: Run the ingestion process for the specified source
    # Config built after input validation to ensure correct parameters are passed to the ingestion function.

    config = IngestionConfig(
        source=args.source, start_date=start_date, end_date=end_date
    )

    try:
        run_ingestion(config)
        return 0  # Return 0 for successful execution
    except NotImplementedError:
        logger.error("Ingestion for source '%s' is not implemented yet.", config.source)
        return 1  # Return 1 for exceptions
    except Exception:
        logger.exception("An unexpected error occurred")
        return 1  # Return 1 for exceptions


if __name__ == "__main__":
    raise SystemExit(main())
